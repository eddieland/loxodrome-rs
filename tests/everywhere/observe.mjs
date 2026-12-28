// Keep the ordinary report intact. Aggregate reads alone could hide a bad
// guard when two slides share a post. Re-run one owner at a time, including
// skipped links, and name the row dependencies while the map is still open.
import * as page from "../../page/rules.mjs";

export function observe(core, rule, profile = "", { ask, report } = page) {
  const result = report(core, [rule], profile, [], { recordPasses: true });
  if (result.stopped.length) return { report: result, reads: null };
  const reads = {};
  const id = n => ask(core, "id_of", "", n);
  const { number } = rule;
  rule.start();
  core.judge_reads(number, 1);
  try {
    for (const first of ask(core, "subjects", JSON.stringify(rule.facts.kinds))) {
      const count = core.judge_begin(number, first);
      for (let i = 0; i < count; i++) {
        const other = core.judge_at(number, first, i);
        if (other !== -2) rule.one(first, other);
      }
      const said = ask(core, "judge_said", "", number);
      reads[id(first)] = said.reads.map(id).sort();
    }
  } finally {
    core.judge_reads(number, 0);
  }
  return { report: result, reads };
}
