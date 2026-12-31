// One change at a time. Run after make test-native builds the park modules.
import { compiled } from "./same.mjs";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Pieces } from "../page/pieces.mjs";
import { judge } from "../page/index.mjs";
import { Rule, ask, openMap, report } from "../page/rules.mjs";

const read = name => readFileSync(name, "utf8");
const layout = "target/park.json", path = "target/post_near.py.wasm";
const rule = readFileSync(path);
// A second rule section must stop the module in both hosts.
{
  const twice = Buffer.concat([rule, Buffer.from("\0\x07\x04rule{}")]);
  const file = "target/two-sections.wasm", rows = "tests/park/single.json";
  writeFileSync(file, twice);
  const cmd = spawnSync("target/debug/lox-judge", [layout, rows, file], { encoding: "utf8" });
  const web = await judge(read(layout), read(rows), [twice]);
  assert.deepEqual([JSON.parse(cmd.stdout).stopped.length, web.stopped.length], [1, 1]);
  assert.equal(cmd.status, 1);
  const repeated = /rule section appears twice/;
  assert.match(JSON.parse(cmd.stdout).stopped[0].why, repeated);
  assert.match(web.stopped[0].why, repeated);
  assert.equal(web.stopped[0].code, "M002");
  assert.equal(JSON.parse(cmd.stdout).stopped[0].code, web.stopped[0].code);
  const core = await loadCore(readFileSync("page/pieces.wasm"));
  assert.throws(() => new Pieces(core, read(layout), [twice]), repeated);
}
const pieces = new Pieces(await loadCore(readFileSync("page/pieces.wasm")), read(layout), [rule]);
{
  const rows = JSON.stringify({ crs: "OGC:CRS84", slide: [{ id: "N", geometry: [[0, 0], [10000, 0]] }] });
  const args = JSON.stringify([read(layout), rows, pieces.inputs, [[], []], 4096, { N: [0, 0] }]);
  const repeated = args.replace('"N":[0,0]', '"N":[9,9],"N":[0,0]');
  assert.throws(() => ask(pieces.core, "piece_cut", repeated), /N.*once/);
}
const park = JSON.parse(read("tests/park/single.json"));
park.slide.push({ id: "T", geometry: [[0, 0], [10000, 0]], posts: ["Q"], age_group: "all" });
park.post.push({ id: "Q", geometry: [10000, 10000], age_group: "all" });
park.chute = [{ id: "C", geometry: [[0, 0, 500], [20000, 0, 0]], is_wet: false }];
park.pit = [{ id: "B", geometry: {shell:[[0, 0], [8000, 0], [0, 8000]]}, depth: 200 }];
park.units = { pit: { depth: "mm" } };

const cases = [
  [() => {}, []],
  [p => p.slide[0].age_group = "big", ["slide.S.age_group"]],
  [p => p.slide[0].posts = ["B"], ["slide.S.posts"]],
  [p => p.slide[0].posts = ["Z"], ["slide.S.posts"]],
  [p => p.post[0].geometry = [0,91000000000], ["post.P.geometry"]],
  [p => p.chute[0].is_wet = "yes", ["chute.C.is_wet"]],
  [p => p.pit[0].depth = "deep", ["pit.B.depth"]],
  [p => p.slide[0].age_grop = "all", ["slide.S.age_grop"]],
  [p => p.slyde = [{ id: "X" }], null],
  [p => delete p.units, ["pit.B.depth"]],
  [p => p.post.push({ id: "P", geometry: [0, 0] }), ["post.P.id","post.P.id"]],
  [p => p.chute[0].geometry[1][2] = "bad", ["chute.C.geometry"]],
  [p => p.post[0] = 7, ["post.null.row","slide.S.posts"]],
  [p => p.pit[0].depth = "large-integer", ["pit.B.depth"]],
  [p => Object.assign(p.pit[0], { zzz: 0, aaa: { z: 1, a: 2 } }), ["pit.B.aaa"]],
  [p => p.units.pit.depth = "steps", ["pit.B.depth"]],
  [p => p.covers = {shell: [[0,0],[1,1],[0,1],[1,0]]}, null],
  [p => p.chute[0].geometry[1][2] = "whole-decimal", []],
  [p => p.chute[0].geometry[1][2] = 2000.5, ["chute.C.geometry"]],
  [null, null],
];
const codes = [
  [], ["invalid_choice"], ["wrong_link_kind"], ["missing_target"], ["geometry"],
  ["invalid_boolean"], ["invalid_number"], ["unknown_property"], ["unknown_kind"],
  ["missing_unit"], ["duplicate_id", "duplicate_id"], ["height"],
  ["invalid_row", "missing_target"], ["invalid_number"], ["unknown_property"], ["invalid_unit"],
  ["invalid_coverage"], [], ["height"], ["invalid_json"]
];
const samples = cases.map(([change]) => {
  const data = structuredClone(park);
  if (!change) return "{";
  change(data);
  return JSON.stringify(data).replace('"whole-decimal"', "2000.0").replace('"large-integer"', "9007199254740993");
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
  assert.deepEqual(compiled(python[i], rule), report);
  assert.deepEqual(report.stopped, []);
  const issues = [...report.problems,...report.findings.filter(f=>f.rule.startsWith("schema."))];
  assert.deepEqual(issues.map(p=>p.code ?? p.rule.slice(7)), codes[i]);
  if (text.includes("9007199254740993")) assert.equal(issues[0].found,"9007199254740993");
  assert.equal(new Set(issues.map(p=>p.key)).size, issues.length);
  for (const p of issues) {
    assert.ok(p.key.startsWith(p.rule ?? "schema."+p.code));
    if (!p.fatal) {
      for (const alias of ["text", "id", "code"]) assert.ok(!(alias in p));
    }
    if (p.fatal || p.rule==="schema.geometry" || p.rule==="schema.invalid_row") assert.equal(p.at,null);
    else if (p.rule==="schema.height") assert.deepEqual(p.at,{lon_ndeg:20000,lat_ndeg:0});
    else {
      const g = JSON.parse(text)[p.kind][p.row-1].geometry;
      const [lon_ndeg,lat_ndeg]=g.shell?.[0] ?? (Array.isArray(g[0]) ? g[0] : g);
      assert.deepEqual(p.at,{lon_ndeg,lat_ndeg});
    }
  }
  if (expected) {
    const { plan, rows } = pieces.cut(text, [[1], [1]]);
    const replies = plan.pieces.map((part, j) => pieces.work(part, rows[j]));
    assert.deepEqual(pieces.join(plan, replies.reverse()).report, report);
    assert.deepEqual(issues.map(p => [p.kind, String(p.subjects[0] ?? null), p.property].join(".")), expected);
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

// net.tested reads only the test weight. Without a plan even an ample
// weight cannot earn a pass, nor can a low weight produce a verdict.
const nets = JSON.stringify({
  crs: "OGC:CRS84", units: { net: { tested_with: "kg" } },
  net: [
    { id: "west", corner: null, age_group: "all", tested_with: 220 },
    { id: "north", corner: null, age_group: "all", tested_with: 20 },
    { id: "east", corner: null, age_group: "all", tested_with: 20, geometry: [[0, 0], [50000, 0]] },
  ],
});
const [weights] = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.bad_rows", "--net"], {
  input: JSON.stringify([nets]),
}));
assert.deepEqual(weights.problems, []);
assert.deepEqual(weights.stopped, []);
assert.deepEqual(weights.findings.map(f => [f.key, f.subjects]), [
  ["net.tested/east", ["east"]],
  ["schema.geometry/north@geometry", ["north"]],
  ["schema.geometry/west@geometry", ["west"]],
]);
assert.deepEqual(weights.gaps.map(g => g.code), ["G014", "G014"]);
assert.deepEqual(weights.gaps.map(g => [g.key, g.reason, g.cause]), [
  ["net.tested/north", "schema", "schema.geometry/north@geometry"],
  ["net.tested/west", "schema", "schema.geometry/west@geometry"],
]);
const netsPath = "target/bad-nets.json";
writeFileSync(netsPath, nets);
for (const lang of ["py", "rs", "ts"]) {
  const module = `target/net_tested.${lang}.wasm`;
  const native = spawnSync("target/debug/lox-judge", [layout, netsPath, module], { encoding: "utf8" });
  assert.equal(native.status, 4, native.stderr);
  const expected = compiled(weights, module);
  assert.deepEqual(JSON.parse(native.stdout), expected);
  assert.deepEqual(await judge(read(layout), nets, [readFileSync(module)]), expected);
}

// Repair the wrong height first. Both rows have the same plan and both
// stored samples look absent, but only the bad one blocks a promised read.
const engine = await loadCore(readFileSync("page/engine.wasm"));
const chutes = (...chute) => JSON.stringify({ crs: "OGC:CRS84", chute });
const survey = height => ({ geometry: [[0, 0, height], [30000, 0, 0]], is_wet: false });
for (const lang of ["py", "rs", "ts"]) {
  const grade = new Rule(engine, read(layout), readFileSync(`target/chute_grade.${lang}.wasm`));
  const map = openMap(engine, read(layout), chutes(survey(null), survey("bad")));
  ask(engine, "edit", chutes({ id: "west", ...survey("bad") }));
  const cause = "schema.height/west@geometry";
  assert.deepEqual(report(engine, [grade]).findings.map(f => f.key), [cause, "schema.invalid_id/chute/1@id"]);
  ask(engine, "edit", chutes({ id: "east", ...survey(null) }));
  const repaired = report(engine, [grade]);
  assert.deepEqual(repaired.findings.map(f => f.key), [cause]);
  assert.deepEqual(repaired.gaps.map(g => [g.about, g.reason, g.cause]), [
    ["east", "missing_height", undefined],
    ["west", "schema", cause],
  ]);
  grade.close();
  engine.drop_map(map);
}

// The property is the target of the diagnostic, even with reserved characters.
// Its key must survive a change in row order.
const special = structuredClone(park);
special.slide[0].id = "A@/%";
special.slide[0]["bad@/%"] = true;
for (const rows of [special.slide, [...special.slide].reverse()]) {
  const text = JSON.stringify({...special, slide: rows});
  const said = await judge(read(layout), text, [rule]);
  assert.equal(said.findings.find(f=>f.rule==="schema.unknown_property").key, "schema.unknown_property/A%40%2F%25@bad%40%2F%25");
  assert.equal(said.gaps[0].key, "post.near/A%40%2F%25/P");
}

// Use raw text throughout. Parsing to an object first would hide the first net.
const netRow = weight => JSON.stringify([{id: "N", geometry: [[0,0],[10000,0]], corner: null,
  age_group: "all", posts: [], tested_with: weight}]);
const start = '{"crs":"OGC:CRS84","units":{"net":{"tested_with":"kg"}}';
const duplicateNet = `${start},"net":${netRow(10)},"net":${netRow(250)}}`;
const once = `${start},"net":${netRow(10)}}`;
const tested = readFileSync("target/net_tested.py.wasm");
const fromPython = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.bad_rows", "--net"], {
  input: JSON.stringify([duplicateNet, once]),
}));
for (const [i, rows] of [duplicateNet, once].entries()) {
  const file = "target/repeated-table.json";
  writeFileSync(file, rows);
  const cmd = spawnSync("target/debug/lox-judge", [layout, file, "target/net_tested.py.wasm"], {encoding: "utf8"});
  assert.equal(cmd.status, i ? 4 : 3);
  const result = JSON.parse(cmd.stdout);
  assert.deepEqual(await judge(read(layout), rows, [tested]), result);
  assert.deepEqual(compiled(fromPython[i], tested), result);
  if (i) assert.ok(result.findings.some(f => f.key === "net.tested/N"));
  else {
    assert.match(result.problems[0].text, /net.*once/);
    assert.deepEqual(result.findings, []);
    assert.throws(() => pieces.cut(rows, [[1],[1]]), /net.*once/);
  }
}
pieces.close();

// A rule set aside takes priority even when another rule finds something.
const file = "target/bad-rows.json";
writeFileSync(file, samples[0]);
const run = (...args) => spawnSync("target/debug/lox-judge", args, { encoding: "utf8" });
const aside = run(layout, file, path, path);
assert.equal(aside.status, 1);
assert.equal(aside.stderr, "");
assert.equal(JSON.parse(aside.stdout).findings.length, 2);
const repeated = JSON.parse(aside.stdout);
assert.deepEqual(repeated.stopped, [{rule:"post.near",code:"C007",why:"another rule is called post.near too. Give one of them another id"}]);
assert.deepEqual(await judge(read(layout), samples[0], [rule, rule]), repeated);
const [twice] = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.bad_rows", "--repeat"], {input:JSON.stringify([samples[0]])}));
assert.deepEqual(compiled(twice, rule), repeated);
assert.equal(run().status, 2);
assert.equal(run("--help").status, 0);
writeFileSync(file, JSON.stringify({crs:"OGC:CRS84"}));
assert.equal(run(layout, file, path).status, 0);
writeFileSync(file, "{");
const fatal = run("--text", layout, file, path);
assert.equal(fatal.status, 3);
assert.deepEqual(JSON.parse(fatal.stdout), python.at(-1));
console.log(`${cases.length - 1} damaged maps, three matching reports and five distinct exit codes`);
