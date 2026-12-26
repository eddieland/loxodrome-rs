// Identical whole reports, including the three schema failures and their dependants.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

import { loadCore } from "../page/core.mjs";
import { Rule, openMap, report } from "../page/rules.mjs";

const folder = "tests/garden";
const file = folder + "/park.json";
const settings = folder + "/review.toml";
const schema = "target/garden.json";
const layout = readFileSync(schema, "utf8");
const core = await loadCore(readFileSync("page/engine.wasm"));
const modules = ["bed_size.py", "chute_drop.py", "chute_length.py", "door_height.rs", "walk_length.ts"]
  .map(name => "target/" + name + ".wasm");

for (const path of ["", settings]) {
  const profile = path ? readFileSync(path, "utf8") : "";
  const expected = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.test_geometry", path]));
  if (path) assert.deepEqual(expected, JSON.parse(readFileSync("docs/geometry/report.json", "utf8")));
  assert.deepEqual(expected.stopped, []);
  assert.deepEqual(expected.gaps.map(g => g.cause), ["schema.height/old%2F%40@geometry", "schema.required/hut@sill_um", "schema.geometry/spur@geometry"]);
  assert.deepEqual(expected.findings.map(f => f.measured), [1196, 900000, 1670, 1670, 900001, 0, 1, 0, 2226]);
  const issue = expected.findings.find(f => f.key === expected.gaps[0].cause);
  assert.equal(issue.severity, path ? "info" : "error");
  assert.equal(issue.limit.value, 2);
  assert.equal(issue.at.lon_ndeg, 15000);
  const args = [...(path ? ["--profile", path] : []), schema, file, ...modules];
  assert.deepEqual(JSON.parse(execFileSync("target/debug/lox-judge", args)), expected);
  const rules = modules.map(name => new Rule(core, layout, readFileSync(name), [], {profile}));
  for (const rule of rules) assert.deepEqual(rule.check(), []);
  const map = openMap(core, layout, readFileSync(file, "utf8"));
  assert.deepEqual(report(core, rules, profile), expected);
  for (const rule of rules) rule.close();
  core.drop_map(map);
}
console.log("Geometry and validation agree in Python, native and WebAssembly, with and without the profile.");
