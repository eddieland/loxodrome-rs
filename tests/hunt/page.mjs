// The normal page and checked workers have separate engine instances.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { loadCore } from "../../page/core.mjs";
import { Measures, Rule, openMap, report } from "../../page/rules.mjs";
import { Pieces } from "../../page/pieces.mjs";

const [engine, layout, measurements, ...paths] = process.argv.slice(2);
const schema = readFileSync(layout, "utf8");
const [plain, split] = await Promise.all([engine, engine].map(path => loadCore(readFileSync(path))));
const modules = paths.map(path => readFileSync(path));
const own = measurements ? [readFileSync(measurements)] : [];
const measures = own.map(bytes => new Measures(plain, schema, bytes));
const options = { recordPasses: true, recordSkips: true };
const rules = modules.map(bytes => new Rule(plain, schema, bytes, measures));
const worker = new Pieces(split, schema, [...modules, ...own], options);
for await (const line of createInterface({ input: process.stdin })) {
  const { data, cuts } = JSON.parse(line);
  const id = openMap(plain, schema, data);
  const whole = report(plain, rules, "", [], options);
  plain.drop_map(id);
  const { plan, rows } = worker.cut(data, cuts);
  const replies = plan.pieces.map((p, i) => worker.work(p, rows[i])).reverse();
  const result = worker.join(plan, replies);
  assert.deepEqual(result.report, whole);
  console.log(JSON.stringify(whole));
}
