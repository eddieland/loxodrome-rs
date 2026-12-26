// Compare unrounded values and both witnesses, including extrema inside a piece.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Rule, ask, openMap } from "../page/rules.mjs";

const [rows, expected] = JSON.parse(execFileSync("uv", ["run", "python", "-m", "tests.test_along"]));
const core = await loadCore(readFileSync("page/engine.wasm"));
const schema = readFileSync("target/park.json", "utf8");
const map = openMap(core, schema, JSON.stringify(rows));
const kind = JSON.parse(schema).kinds.find((one) => one.name === "chute");
const [a, b] = ask(core, "things", "", kind.number);
const side = (line) => {
  const list = core.list_new();
  core.list_add(list, line);
  return list;
};
const actual = [];
for (const field of [0, 1, 2, 3]) {
  const p = core.along_open(field, side(a), side(b));
  const part = core.along_slice(core.along_slice(p, 0, 4000000, 0), 1, 125000, 0);
  for (const [how, limit] of [0, 0, 1450000, 300000].entries()) actual.push(core.along_stat(part, how, limit));
  const all = core.along_walk(part);
  const readings = Array.from({ length: core.list_count(all) }, (_, i) => core.list_at(all, i));
  for (const r of [core.along_read(part, 0, 0), core.along_read(part, 1, 0), core.along_read(part, 2, 300000), ...readings]) {
    actual.push(core.reading_length(r, 0), core.reading_length(r, 1));
    for (const side of [0, 1]) {
      const place = core.reading_place(r, side);
      actual.push(core.place_lat_ndeg(place), core.place_lon_ndeg(place));
    }
  }
}
core.drop_map(map);
assert.deepEqual(actual.map((value) => {
  const bits = Buffer.alloc(8);
  bits.writeDoubleBE(value);
  return bits.toString("hex");
}), expected);
console.log(`The same bits for ${actual.length} numbers along lines`);

// The first park example has two lines of two positions and just one piece.
// Exhaust the budget on that piece without having to draw an enormous map.
for (const language of ["py", "ts"]) {
  const charged = [];
  const counting = {
    ...core,
    along_steps() {
      charged.push(core.along_steps());
      return charged.length === 2 ? 200_000_000 : charged[0];
    },
  };
  const rule = new Rule(counting, schema, readFileSync(`target/post_passage.${language}.wasm`));
  assert.throws(() => rule.check(), /post_passage.*line \d+: reason 3/);
  assert.deepEqual(charged, [2 * 16 + 4 * 128 + 96, 160]);
  rule.close();
}
