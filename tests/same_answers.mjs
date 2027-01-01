// The page's half of same_answers.py: one line of input, one line per report. Paths are those of the checkout it runs in.
import { readFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";

const at = name => import(pathToFileURL(`${process.cwd()}/page/${name}.mjs`));
const { loadCore } = await at("core");
const { Measures, Rule, ask, openMap, report } = await at("rules");
const { Pieces } = await at("pieces");

const options = { recordPasses: true, recordSkips: true };
const engines = new Map();
/** The rules of one set, opened once in the engine of a page and once in that of a checked worker. */
async function opened({ set, layout, modules, measures }) {
  if (engines.has(set)) return engines.get(set);
  const [plain, split] = await Promise.all(["engine", "pieces"].map(name => loadCore(readFileSync(`page/${name}.wasm`))));
  const own = measures.map(path => readFileSync(path));
  const bytes = modules.map(path => readFileSync(path));
  const known = own.map(one => new Measures(plain, layout, one));
  const refused = [];
  const rules = [];
  for (const one of bytes) {
    try {
      rules.push(new Rule(plain, layout, one, known));
    } catch (wrong) {
      refused.push(wrong);
    }
  }
  const made = { plain, rules, refused, worker: () => new Pieces(split, layout, [...bytes, ...own], options) };
  try {
    const worker = made.worker();
    made.worker = () => worker;
  } catch {
    // The rules of a benchmark have no examples. Each report then says so.
  }
  engines.set(set, made);
  return made;
}

const said = run => {
  try {
    return JSON.stringify(run());
  } catch (wrong) {
    return JSON.stringify({ refused: String(wrong.message ?? wrong) });
  }
};

for await (const line of createInterface({ input: process.stdin })) {
  const { name, set, layout, modules, measures, data, edits, cuts } = JSON.parse(line);
  const { plain, rules, refused, worker } = await opened({ set, layout, modules, measures });
  const tell = (what, text) => process.stdout.write(`${JSON.stringify(["page", what, set, name])}\t${text}\n`);
  let map;
  tell("whole", said(() => {
    map = openMap(plain, layout, data);
    return report(plain, rules, "", refused, options);
  }));
  if (map !== undefined) {
    edits.forEach((edit, i) => tell(`edit ${i}`, said(() => {
      ask(plain, "edit", edit);
      return report(plain, rules, "", refused, options);
    })));
    plain.drop_map(map);
  }
  if (cuts) {
    tell("pieces", said(() => {
      const own = worker();
      const { plan, rows } = own.cut(data, cuts);
      return own.join(plan, plan.pieces.map((piece, i) => own.work(piece, rows[i])).reverse());
    }));
  }
}
