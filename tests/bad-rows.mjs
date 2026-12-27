// One change at a time. Run after make test-native builds the park modules.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Pieces } from "../page/pieces.mjs";
import { judge } from "../page/index.mjs";

const read = name => readFileSync(name, "utf8");
const layout = "target/park.json", path = "target/post_near.py.wasm";
const rule = readFileSync(path);
const pieces = new Pieces(await loadCore(readFileSync("page/pieces.wasm")), read(layout), [rule]);
const park = JSON.parse(read("tests/park/single.json"));
park.slide.push({ id: "T", at: [[0,0],[0,10000]], posts: ["Q"], age_group: "all" });
park.post.push({ id: "Q", at: [[10000,10000]], age_group: "all" });
park.chute = [{ id: "C", at: [[0,0],[0,20000]], heights_mm: [500,0], is_wet: false }];
park.pit = [{ id: "B", at: [[0,0],[0,8000],[8000,0]], depth: 200 }];
park.units = { pit: { depth: "mm" } };

const cases = [
  [() => {}, []],
  [p => p.slide[0].age_group = "big", ["slide.S.age_group"]],
  [p => p.slide[0].posts = ["B"], ["slide.S.posts"]],
  [p => p.slide[0].posts = ["Z"], ["slide.S.posts"]],
  [p => p.post[0].at = [[91000000000,0]], ["post.P.at"]],
  [p => p.chute[0].is_wet = "yes", ["chute.C.is_wet"]],
  [p => p.pit[0].depth = "deep", ["pit.B.depth"]],
  [p => p.slide[0].age_grop = "all", ["slide.S.age_grop"]],
  [p => p.slyde = [{ id: "X" }], null],
  [p => delete p.units, ["pit.B.depth"]],
  [p => p.post.push({ id: "P", at: [[0,0]] }), ["post.P.id","post.P.id"]],
  [p => p.chute[0].heights_mm = [1], ["chute.C.heights_mm"]],
  [p => p.post[0] = 7, ["post.null.row","slide.S.posts"]],
  [p => p.pit[0].depth = "large-integer", ["pit.B.depth"]],
  [p => Object.assign(p.pit[0], { zzz: 0, aaa: { z: 1, a: 2 } }), ["pit.B.aaa"]],
  [p => p.units.pit.depth = "steps", ["pit.B.depth"]],
  [null, null],
];
const codes = [
  [], ["invalid_choice"], ["wrong_link_kind"], ["missing_target"], ["invalid_position"],
  ["invalid_boolean"], ["invalid_number"], ["unknown_property"], ["unknown_kind"],
  ["missing_unit"], ["duplicate_id", "duplicate_id"], ["height_count"],
  ["invalid_row", "missing_target"], ["invalid_number"], ["unknown_property"], ["invalid_unit"], ["invalid_json"]
];
const samples = cases.map(([change]) => {
  const data = structuredClone(park);
  if (!change) return "{";
  change(data);
  return JSON.stringify(data).replace('"large-integer"', "9007199254740993");
});
const python = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.bad_rows"], { input: JSON.stringify(samples) }));
for (const [i, text] of samples.entries()) {
  const [, expected] = cases[i];
  const file = "target/bad-rows.json";
  writeFileSync(file, text);
  const cmd = spawnSync("target/debug/lox-judge", [layout, file, path], { encoding: "utf8" });
  assert.equal(cmd.stderr, "");
  assert.equal(cmd.status, expected ? 4 : 3, text);
  const report = JSON.parse(cmd.stdout);
  assert.deepEqual(await judge(read(layout), text, [rule]), report);
  assert.deepEqual(python[i], report);
  assert.deepEqual(report.stopped, []);
  assert.deepEqual(report.problems.map(p => p.code), codes[i]);
  if (text.includes("9007199254740993")) {
    assert.equal(report.problems[0].found, "9007199254740993");
  }
  assert.equal(new Set(report.problems.map(p => p.key)).size, report.problems.length);
  for (const p of report.problems) {
    assert.ok(p.key.startsWith("schema." + p.code));
    assert.ok("kind" in p && "id" in p && "property" in p && "found" in p && p.expected && p.text);
    if (p.fatal || p.code === "invalid_position" || p.code === "invalid_row") {
      assert.equal(p.at, null);
    } else {
      const [lat_ndeg, lon_ndeg] = JSON.parse(text)[p.kind][p.row-1].at[0];
      assert.deepEqual(p.at, {lat_ndeg, lon_ndeg});
    }
  }
  if (expected) {
    const { plan, rows } = pieces.cut(text, [[1], [1]]);
    const replies = plan.pieces.map((part, j) => pieces.work(part, rows[j]));
    assert.deepEqual(pieces.join(plan, replies.reverse()).report, report);
    assert.deepEqual(report.problems.map(p => [p.kind, String(p.id), p.property].join(".")), expected);
    assert.ok(report.findings.some(f => f.key === "post.near/T/Q"));
  } else {
    assert.equal(report.problems.length, 1);
    assert.equal(report.problems[0].fatal, true);
    for (const said of [report, report.tried]) {
      assert.deepEqual(said.findings, []);
      assert.deepEqual(said.gaps, []);
      assert.deepEqual(said.not_in_data, {});
    }
  }
}

// The property is the target of the diagnostic, even with reserved characters.
// Its key must survive a change in row order.
const special = structuredClone(park);
special.slide[0].id = "A@/%";
special.slide[0]["bad@/%"] = true;
for (const rows of [special.slide, [...special.slide].reverse()]) {
  const text = JSON.stringify({...special, slide: rows});
  const said = await judge(read(layout), text, [rule]);
  assert.equal(said.problems[0].key, "schema.unknown_property/A%40%2F%25@bad%40%2F%25");
  assert.equal(said.gaps[0].key, "post.near/A%40%2F%25/P");
}
pieces.close();

// A rule set aside takes priority even when another rule finds something.
const file = "target/bad-rows.json";
writeFileSync(file, samples[0]);
const run = (...args) => spawnSync("target/debug/lox-judge", args, { encoding: "utf8" });
const aside = run(layout, file, path, path);
assert.equal(aside.status, 1);
assert.match(aside.stderr, /set aside/);
assert.equal(JSON.parse(aside.stdout).findings.length, 2);
const repeated = JSON.parse(aside.stdout);
assert.deepEqual(repeated.stopped, [{rule:"post.near",why:"another rule is called post.near too. Give one of them another id"}]);
assert.deepEqual(await judge(read(layout), samples[0], [rule, rule]), repeated);
const [twice] = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.bad_rows", "--repeat"], {input:JSON.stringify([samples[0]])}));
assert.deepEqual(twice, repeated);
assert.equal(run().status, 2);
assert.equal(run("--help").status, 0);
writeFileSync(file, "{}");
assert.equal(run(layout, file, path).status, 0);
writeFileSync(file, "{");
const fatal = run("--text", layout, file, path);
assert.equal(fatal.status, 3);
assert.deepEqual(JSON.parse(fatal.stdout), python.at(-1));
console.log(`${cases.length - 1} damaged maps, three matching reports and five distinct exit codes`);
