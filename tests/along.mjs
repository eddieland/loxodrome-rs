// Compare unrounded values and both witnesses, including extrema inside a piece.
import "./root.mjs";
import "./reference.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Rule, ask, openMap } from "../page/rules.mjs";

const [rows, expected] = JSON.parse(execFileSync("uv", ["run", "python", "-m", "tests.test_along"]));
const core = await loadCore(readFileSync("page/engine.wasm"));
globalThis.core = core;
const { Profile, mm } = await import("../typescript/rules.ts");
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
const fields = [0, 1, 2, 3].map((field) => core.along_open(field, side(a), side(b)));
const changes = fields.slice(1, 3).map((p) => core.along_change(p, 200000));
changes.push(core.along_change(changes[1], 200000));
for (const p of [...fields, ...changes]) {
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
  for (const swing of new Profile(part).swings(mm(100))) {
    actual.push(swing.change.base, swing.length.base);
    for (const r of [swing.start, swing.end]) {
      actual.push(r.value.base, r.after.base);
      for (const place of [r.at, r.beside]) {
        actual.push(core.place_lat_ndeg(place._number), core.place_lon_ndeg(place._number));
      }
    }
  }
}
core.drop_map(map);
const bitsOf = (value) => {
  const bits = Buffer.alloc(8);
  bits.writeDoubleBE(value);
  return bits.toString("hex");
};
assert.deepEqual(actual.map(bitsOf), expected);
console.log(`The same bits for ${actual.length} numbers along lines`);

const calls = ["py", "ts", "rs"].map((language) => {
  const seen = [];
  const tracing = {
    ...core,
    reading_length(reading, after) {
      const value = core.reading_length(reading, after);
      if (!after) seen.push(bitsOf(value));
      return value;
    },
    reading_place(reading, side) {
      const place = core.reading_place(reading, side);
      seen.push(bitsOf(core.place_lat_ndeg(place)), bitsOf(core.place_lon_ndeg(place)));
      return place;
    },
  };
  const rule = new Rule(tracing, schema, readFileSync(`target/post_passage.${language}.wasm`));
  assert.deepEqual(rule.check(), []);
  rule.close();
  return seen;
});
assert(calls[0].length > 0);
for (const numbers of calls) assert.deepEqual(numbers, calls[0]);
console.log(`The same bits for ${calls[0].length} numbers read by Python, TypeScript and Rust rules`);

// Many small moves, an exact reversal, tied ends and a last rise
// with only a small dip at the end. Pin the larger rise.
const levels = [0, 40, 80, 120, 160, 60, 60, 110, 150, 140, 300, 300, 260];
const climb = openMap(core, schema, JSON.stringify({ crs: "OGC:CRS84",
  chute: [{ id: "C", geometry: levels.map((z, i) => [i * 1000, 0, z]) }],
}));
for (const language of ["py", "ts", "rs"]) {
  const rule = new Rule(core, schema, readFileSync(`target/chute_rises.${language}.wasm`));
  const { findings, gaps } = rule.all();
  assert.deepEqual(gaps, []);
  assert.equal(findings.length, 1);
  const [{ measured, at, shown }] = findings;
  assert.deepEqual([measured, at.lon_ndeg, shown.to.lon_ndeg], [240, 6000, 10000]);
  rule.close();
}
core.drop_map(climb);

// Every bounding box overlaps when both banks retrace the same edge.
// A budget supplied before the search must stop it before making a profile.
const folded = Array.from({ length: 33 }, (_, i) => [i % 2 * 20000, 0, null]);
const foldMap = openMap(core, schema, JSON.stringify({ crs: "OGC:CRS84",
  chute: [{ id: "A", geometry: folded }, { id: "B", geometry: folded }],
}));
const [out, back] = ask(core, "things", "", kind.number).map(side);
const overlapCost = 2 * 16 + 66 * 128 + 32 * (32 * 96 + 31 * (24 + 80));
assert(core.along_open(3, out, back) >= 0);
assert.equal(core.along_steps(), overlapCost);
core.begin(0, -1);
const banks = ask(core, "things", "", kind.number).map(side);
core.along_budget(10000);
assert.equal(core.along_open(3, ...banks), -1);
assert.equal(core.along_steps(), 10001);
assert.equal(core.why(), -1);
const profile = core.along_open(3, ...banks);
assert(profile >= 0);
assert.equal(core.along_steps(), overlapCost);
core.along_budget(100);
assert.equal(core.along_read(profile, 0, 0), -1);
assert.equal(core.along_steps(), 101);
assert(core.along_read(profile, 0, 0) >= 0);
assert.equal(core.along_steps(), 32 * 160);
console.log(`Folded banks cost ${overlapCost} steps and stop at 10,000`);
core.drop_map(foldMap);

// These banks need more steps than a compiled rule has without a reason.
const retraced = Array.from({ length: 1025 }, (_, i) => [i % 2 * 20000, 0]);
const overBudget = openMap(core, schema, JSON.stringify({ crs: "OGC:CRS84",
  net: [], post: [{ id: "P", geometry: [0, 0] }],
  slide: ["A", "B"].map((id) => ({ id, geometry: retraced, posts: ["P"] })),
}));
for (const language of ["py", "ts"]) {
  const limits = [];
  const charged = [];
  const counting = {
    ...core,
    along_budget(steps) {
      limits.push(steps);
      return core.along_budget(steps);
    },
    along_steps() {
      const steps = core.along_steps();
      charged.push(steps);
      return steps;
    },
  };
  const rule = new Rule(counting, schema, readFileSync(`target/post_passage.${language}.wasm`));
  assert.throws(() => rule.all(), /post_passage.*line \d+: the rule ran out of steps/);
  assert.equal(limits.length, 1);
  assert(limits[0] > 199_000_000 && limits[0] < 200_000_000);
  assert.deepEqual(charged, [limits[0] + 1]);
  rule.close();
}
core.drop_map(overBudget);
