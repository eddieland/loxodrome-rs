// Faults in the comparison itself must also turn the check red.
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { compile } from "../random_rules/build.mjs";
import { check } from "./compare.mjs";

const builds = { "park.check": { module: "1234", version: 1 } };
const files = { py: builds, ts: builds, rs: builds };
const blank = { findings: [], gaps: [], passed: [], not_in_data: {}, stopped: [] };
const report = { ...blank, tried: blank, notes: [], problems: [], builds };
const reads = { S: ["S"] };
const expected = { findings: [], gaps: [], passed: [], pass_readings: [], not_in_data: {}, reads };
const stages = ["py source", "ts source", "py native", "py browser", "rs native", "rs browser", "ts native", "ts browser"];
const cases = Object.fromEntries(stages.map(stage => [stage, { reads, report }]));
const status = (result, answer = expected) => check(result, [answer, answer], files).status;
assert.equal(status(cases), "equal");
for (const stage of stages) {
  const changed = observation => status({ ...cases, [stage]: observation });
  assert.equal(changed(undefined), "unfinished");
  assert.equal(changed({ error: "deadline" }), "unfinished");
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
