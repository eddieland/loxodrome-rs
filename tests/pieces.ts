/** Typecheck the full host sequence independently of the module source language. */
import { Pieces } from "../page/pieces.mjs";

export function checkedReport(core: object, schema: string, modules: Uint8Array[], map: string) {
  const rules = new Pieces(core, schema, modules);
  try {
    const { plan, rows } = rules.cut(map, [[0], [0]]);
    const receipts = plan.pieces.map((piece, i) => rules.work(piece, rows[i]!));
    const { jobs, report } = rules.join(plan, receipts);
    const incomplete = jobs.filter((job) => job.status === "no_verdict");
    const identities: [string, string[]][] = [...report.findings, ...report.gaps].map(
      answer => [answer.key, answer.subjects],
    );
    return { report, incomplete, identities };
  } finally {
    rules.close();
  }
}
