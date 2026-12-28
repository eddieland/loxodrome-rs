// Same park, rule, settings and report in Python, the page and the native host.
import { compiled, nativeReport } from "./same.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { judge } from "../page/index.mjs";
import { loadCore } from "../page/core.mjs";
import { Rule, describeLimit, openMap, report } from "../page/rules.mjs";
import { scripts } from "../typescript/scripts-in-node.mjs";

assert.equal(
  describeLimit({ name: "max_start_mm", certain: false, alternatives: ["max_end_mm"] }, "1900 mm"),
  "1900 mm (max_start_mm, possible breach). At least one limit is broken. Other possible breaches include max_end_mm.",
);

const { also, atMost, Length, rule: interpreted } = await import(scripts("export const rule_also = () => -1;"));
for (const [declaration, value, need] of [
  [atMost("max_exit_mm", Length), new Length(NaN), "finite"],
  [atMost("max_posts"), 1.5, "whole"],
]) {
  const bad = interpreted({ numbers: [declaration], judge: () => also(declaration.name, value) });
  assert.throws(() => bad.judge(), { message: `Supply a ${need} number for the additional reading ${declaration.name}` });
}

const core = await loadCore(readFileSync("page/engine.wasm"));
const layout = "target/park.json";
const map = "tests/park/rides.json";
const schema = readFileSync(layout, "utf8");
const data = readFileSync(map, "utf8");
openMap(core, schema, data);
const count = JSON.parse(data).chute.length;
const choices = [
  ["", 1],
  ["max_start_mm=2100", 1],
  ["max_end_mm=280", 1],
  ["except=[{any=[{staffed=true},{has_rail=true}], max_end_mm=300}]", 1],
  ["min_run_mm=700", 2],
  ["min_run_mm=700\nmax_end_mm=280", 2],
];
const references = choices.map(([change, runs]) => {
  const profile = change && `["chute.run"]\nversion=1\nwhy="review"\n${change}`;
  const expected = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.test_numbers"], { input: profile }));
  assert.deepEqual(expected.stopped, []);
  return { profile, runs, expected };
});

for (const language of ["py", "rs", "ts"]) {
  const file = `target/chute_run.${language}.wasm`;
  const profiles = references.map(item => ({ ...item, expected: compiled(item.expected, file) }));
  const rule = new Rule(core, schema, readFileSync(file));
  rule.remember();
  let calls = 0;
  const one = rule.one.bind(rule);
  rule.one = (...args) => {
    calls++;
    return one(...args);
  };
  for (const { profile, runs, expected } of profiles) {
    rule.lay({ profile });
    assert.deepEqual(report(core, [rule], profile), expected);
    assert.deepEqual(await judge(schema, data, [readFileSync(file)], { profile }), expected);
    assert.equal(calls, count * runs);
    writeFileSync("target/review.toml", profile);
    const native = nativeReport(["--profile", "target/review.toml", layout, map, file]);
    assert.deepEqual(JSON.parse(native), expected);
  }
  assert.throws(() => rule.lay({ profile: profiles.at(-1).profile.replace("max_end_mm", "max_edn_mm") }), /max_edn_mm/);
  assert.deepEqual(report(core, [rule]), profiles.at(-1).expected);
  // The original examples keep their own values under both kinds of edit.
  const original = readFileSync("tests/park/rules/chute_run.toml", "utf8");
  rule.lay({ file: original.replace("value = 1000", "value = 700").replace("value = 300", "value = 280") });
  // Only profiles get warnings when the default leaves a local exception in force.
  assert.deepEqual(report(core, [rule]), { ...profiles.at(-1).expected, notes: [] });
  assert.equal(calls, count * 2);
  assert.deepEqual(rule.check(), []);
  rule.close();
}

const { judge_nothing: _rememberNothing, ...incomplete } = core;
assert.throws(() => new Rule(incomplete, schema, readFileSync("target/post_room.py.wasm")), /Update the engine/);
console.log("Named numbers agree in every host and limit edits reuse readings");

const crossing = JSON.stringify({
  crs: "OGC:CRS84",
  chute: [
    { id: "A", geometry: [[-9000, 0, 2000], [9000, 0, 2000]] },
    { id: "B", geometry: [[0, -9000, 0], [0, 9000, 0]] },
  ],
});
writeFileSync("target/crossing.json", crossing);
for (const language of ["py", "rs", "ts"]) {
  const file = `target/chute_band.${language}.wasm`;
  const result = await judge(schema, crossing, [readFileSync(file)]);
  assert.deepEqual(result.stopped, []);
  assert.deepEqual(result, JSON.parse(nativeReport([layout, "target/crossing.json", file])));
  const [finding] = result.findings;
  assert.equal(finding.measured, 2000);
  assert.equal(finding.limit.value, 1200);
  assert.deepEqual(finding.limit.upper, { name: "room_mm", value: 2800, where: { staffed: "true" } });
}

// Compare the full report, including two passes on the very same link.
{
  const rows = "tests/park/tethers.json";
  const python = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.test_exact_limits"]));
  assert.deepEqual(python.findings.map(f => [f.key, f.measured, f.unit, f.limit.value, f.limit.comparison]),
    [["post.tether/S/Q", 1500.253, "mm", 1500, "exact"]]);
  const pass = ["post.tether/S/P", 1499.696, "exact"];
  assert.deepEqual(python.pass_readings.map(p => [p.key, p.readings[0].measured, p.readings[0].comparison]), [pass, pass]);
  for (const language of ["py", "rs", "ts"]) {
    const file = `target/post_tether.${language}.wasm`;
    const expected = compiled(python, file);
    assert.deepEqual(JSON.parse(nativeReport(["--record-passes", layout, rows, file])), expected);
    assert.deepEqual(await judge(schema, readFileSync(rows, "utf8"), [readFileSync(file)], { recordPasses: true }), expected);
  }
}

// The same stored distances must also work when only the settings change.
openMap(core, schema, readFileSync("tests/park/tethers.json", "utf8"));
for (const language of ["py", "rs", "ts"]) {
  const rule = new Rule(core, schema, readFileSync(`target/post_near.${language}.wasm`));
  rule.remember();
  let calls = 0;
  const one = rule.one.bind(rule);
  rule.one = (...args) => {
    calls++;
    return one(...args);
  };
  for (const how of ["rounded", "exact", "rounded", "default"]) {
    const choice = how === "default" ? "" : `[comparison]\nmax_gap_mm="${how}"`;
    rule.lay({ file: `severity="error"
max_gap_mm=1500
why="Reach the frame"
${choice}` });
    const said = report(core, [rule], "", [], { recordPasses: true });
    assert.deepEqual(said.gaps, []);
    assert.deepEqual(said.findings.map(f => [f.measured, f.limit.comparison]), how === "exact" ? [[1500.253, "exact"]] : []);
    assert.equal(said.passed.length, how === "exact" ? 2 : 3);
    assert.equal(calls, 2); // Two distinct links, even though P appears twice.
  }
  rule.close();
}

// Preview a real compiled rule. Compare every occurrence against a second
// judgement with the full reading requested explicitly in adjacent settings.
{
  const rows = JSON.parse(readFileSync("tests/park/tethers.json"));
  rows.slide[0].posts = ["Q", "P", "Q"];
  const map = "target/preview.json";
  writeFileSync(map, JSON.stringify(rows));
  for (const language of ["py", "rs", "ts"]) {
    const base = `target/preview.${language}`;
    const file = base + ".wasm";
    writeFileSync(file, readFileSync(`target/post_near.${language}.wasm`));
    const settings = 'severity="error"\nmax_gap_mm=1500\nwhy="Reach the frame"\n';
    const run = (...flags) => nativeReport(["--record-passes", ...flags, layout, map, file]);
    writeFileSync(base + ".toml", settings);
    const ordinary = run();
    const { exact_preview, ...current } = JSON.parse(run("--preview-exact"));
    assert.deepEqual(current, JSON.parse(ordinary));
    assert.deepEqual(run(), ordinary);
    assert.deepEqual(exact_preview.unavailable, []);
    const [rule] = exact_preview.rules;
    assert.equal(rule.passes, 3);
    assert.equal(rule.limits[0].changed, 2);
    assert.deepEqual(rule.changes.map(c => c.occurrence), [1, 3]);
    writeFileSync(base + ".toml", settings + '[comparison]\nmax_gap_mm="exact"\n');
    const exact = JSON.parse(run());
    assert.deepEqual(exact.passed, ["post.near/S/P"]);
    assert.deepEqual(exact.gaps, []);
    assert.deepEqual(current.passed, [...exact.passed, ...exact.findings.map(f => f.key)].sort());
    assert.deepEqual(rule.changes.map(c => [c.key, c.before.status, c.exact.status, c.limits[0].measured]),
      exact.findings.map(f => [f.key, "pass", "finding", f.measured]));
  }
}
