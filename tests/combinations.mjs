// Python checks these complete reports against exhaustive flag assignments.
import "./pieces-engine.mjs";
import { compiled } from "./same.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Pieces } from "../page/pieces.mjs";
import { Rule, openMap, report } from "../page/rules.mjs";

const { data, cuts, cases } = JSON.parse(readFileSync("target/combinations.json", "utf8"));
const layout = readFileSync("target/park.json", "utf8");
const core = await loadCore(readFileSync("page/engine.wasm"));
const pieces = await loadCore(readFileSync("page/pieces.wasm"));
const count = JSON.parse(data).chute.length;
const map = openMap(core, layout, data);
for (const language of ["py", "rs", "ts"]) {
  const bytes = readFileSync(`target/chute_run.${language}.wasm`);
  const saved = new Rule(core, layout, bytes);
  saved.remember();
  let calls = 0;
  const one = saved.one.bind(saved);
  saved.one = (...args) => {
    calls++;
    return one(...args);
  };
  for (const { file, report: reference } of cases) {
    const expected = compiled(reference, bytes);
    const fresh = new Rule(core, layout, bytes, [], { file });
    assert.deepEqual(report(core, [fresh]), expected);
    fresh.close();
    saved.lay({ file });
    assert.deepEqual(report(core, [saved]), expected);
    assert.equal(calls, count);
    const worker = new Pieces(pieces, layout, [bytes], { files: { "chute.run": file } });
    const { plan, rows } = worker.cut(data, cuts);
    assert.ok(plan.pieces.length > 1);
    const replies = plan.pieces.map((piece, i) => worker.work(piece, rows[i])).reverse();
    assert.deepEqual(worker.join(plan, replies).report, expected);
    worker.close();
  }
  saved.close();
}
core.drop_map(map);
console.log(`${cases.length} settings × ${count} rides agree with exhaustive flag choices, fresh, replayed and in pieces`);
