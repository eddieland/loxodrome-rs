// Faults in the comparison itself must also turn the check red.
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { compile } from "../random_rules/build.mjs";
import { check, combined } from "./compare.mjs";

const equal = { status: "equal" };
for (const status of ["stopped", "specified", "different", "refused", "unfinished"]) {
  const other = { status, reason: "keep the reason" };
  assert.deepEqual(combined([equal, other]), other);
  assert.deepEqual(combined([other, equal]), other);
}

const builds = { "park.check": { module: "1234", version: 1 } };
const files = { py: builds, ts: builds, rs: builds };
const blank = { findings: [], gaps: [], passed: [], not_in_data: {}, stopped: [] };
const report = { ...blank, tried: blank, notes: [], problems: [], builds };
const reads = { S: ["S"] };
const expected = { findings: [], gaps: [], passed: [], pass_readings: [], not_in_data: {}, reads };
const stages = ["py source", "ts source", "py native", "py browser", "rs native", "rs browser", "ts native", "ts browser"];
const cases = Object.fromEntries(stages.map(stage => [stage, { reads, report }]));
const status = (result, answer = expected, missing = {}) => check(result, [answer, answer, null, missing], files).status;
assert.equal(status(cases), "equal");
for (const stage of stages) {
  const changed = observation => status({ ...cases, [stage]: observation });
  assert.equal(changed(undefined), "unfinished");
  assert.equal(changed({ error: "deadline" }), "unfinished");
  assert.equal(changed({ error: "deadline", report, reads }), "unfinished");
  assert.equal(changed({ report }), "unfinished");
  assert.equal(changed({ report: {}, reads }), "unfinished");
  assert.equal(changed({ refused: true, error: "example" }), "refused");
  assert.equal(changed({ report: { ...report, problems: ["bad map"] } }), "refused");
  assert.equal(changed({ reads: { S: ["P", "S"] }, report }), "different");
}
for (const change of [{ missing_tables: { slide: ["park.check"] } }, { builds: {} },
  { tried: { ...blank, stopped: ["halt"] } }, { notes: ["unknown input"] }]) {
  assert.equal(status({ ...cases, "py browser": { reads, report: { ...report, ...change } } }), "different");
}
const stopped = { ...report, stopped: [{ rule: "park.check", why: 'it stopped at S: emit repeated partner "P"' }] };
const halted = Object.fromEntries(stages.map(stage => [stage, { reads: null, report: stopped }]));
const duplicate = { stop: "duplicate", subject: "S", partner: "P" };
assert.equal(status(halted, duplicate), "stopped");
assert.equal(status(halted, { ...duplicate, partner: "Q" }), "different");

// Identical wrong rule ids in every host must still contradict the reference.
const point = { lon_ndeg: 0, lat_ndeg: 0 };
const finding = { key: "park.check/S", subjects: ["S"], at: point, measured: 2, unit: "" };
const answer = { ...finding, name: "max_count", limit: 1, comparison: "rounded" };
const right = { ...finding, rule: "park.check", limit: { name: "max_count", value: 1 } };
const findings = one => Object.fromEntries(stages.map(stage => [stage, { report: { ...report, findings: [one] }, reads }]));
assert.equal(status(findings(right), { ...expected, findings: [answer] }), "equal");
assert.equal(status(findings({ ...right, rule: "park.wrong" }), { ...expected, findings: [answer] }), "different");

// A stop clears only this rule. Preserve the full schema diagnostic.
const absent = { key: "schema.missing_target/S@posts", subjects: ["S"], property: "posts" };
const diagnostic = { ...absent, rule: "schema.missing_target", found: { id: "lost" } };
const onStop = { report: { ...stopped, findings: [diagnostic] }, reads: null };
const reports = Object.fromEntries(stages.map(stage => [stage, onStop]));
const withSchema = { ...duplicate, findings: [absent] };
const missing = { [absent.key]: "lost" };
assert.equal(status(reports, withSchema, missing), "stopped");
assert.equal(status(reports, withSchema, { [absent.key]: "other" }), "different");
const wrong = { ...diagnostic, found: { id: "other" } };
reports["py source"] = { report: { ...stopped, findings: [wrong] }, reads: null };
assert.equal(status(reports, withSchema, missing), "different");

// A successful exit without a new file must never reuse yesterday's bytes.
mkdirSync("target", { recursive: true });
const dir = mkdtempSync("target/empty-compiler-");
try {
  const base = dir + "/test";
  writeFileSync(base + ".py.wasm", "stale");
  writeFileSync(base + ".py", "pass");
  assert.throws(() => compile({ base, r: {} }, "py", dir, ".venv/bin/python"), { code: "ENOENT" });
} finally {
  rmSync(dir, { recursive: true, force: true });
}
