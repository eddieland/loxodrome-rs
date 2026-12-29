// An observation is per map and profile. The whole reports must agree too:
// keep repeated keys in report order, schema diagnostics, places and notes.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { setImmediate } from "node:timers/promises";
import { isDeepStrictEqual as same } from "node:util";
import { loadCore } from "../../page/core.mjs";
import { openMap } from "../../page/rules.mjs";
import { reference as typescript } from "../reference.mjs";
import { compiled } from "../same.mjs";
import { json, langs } from "./build.mjs";
import { hosts } from "./hosts.mjs";
import { observe } from "./observe.mjs";

function predictions(turns) {
  const input = turns.map(({ c, park, profile }) => [c.r, park, profile === c.profiles[1]]);
  const result = JSON.parse(execFileSync(".venv/bin/python", ["-I", "tests/everywhere/reference.py"], {
    input: JSON.stringify(input), maxBuffer: 64 * 1024 * 1024,
  }));
  assert.equal(result.length, turns.length);
  return result;
}

async function sources(layout, turns) {
  const schema = JSON.stringify(layout);
  const core = await loadCore(readFileSync("page/engine.wasm"));
  for (const turn of turns) {
    // A cached TypeScript import only yields to microtasks. Let Node
    // start the native workers and feed Chromium while source runs too.
    await setImmediate();
    const { c, park, profile } = turn;
    let map, rule;
    try {
      map = openMap(core, schema, JSON.stringify(park));
      rule = await typescript(core, layout, c.said, c.file, []);
      if (profile) rule.lay({ profile });
      turn.results["ts source"] = observe(core, rule, profile);
    } catch (error) {
      turn.results["ts source"] = { error: error.message };
    } finally {
      rule?.close();
      if (map !== undefined) core.drop_map(map);
    }
  }
}

export async function compare({ layout, cases }) {
  const turns = [], jobs = [];
  for (const c of cases) {
    if (c.error) continue;
    const answers = json(c.base + ".answers.json");
    c.said = json(c.base + ".ts.json");
    c.builds = Object.fromEntries(langs.map(lang =>
      [lang, compiled({ problems: [] }, c.base + "." + lang + ".wasm").builds]));
    assert.equal(answers.length, c.maps.length * c.profiles.length);
    let next = 0;
    for (const [i, park] of c.maps.entries()) {
      for (const profile of c.profiles) {
        turns.push({ c, park, profile, i, results: { "py source": answers[next++] } });
        for (const lang of langs) jobs.push({ base: c.base, lang, profile, park, check: c.check });
      }
    }
  }
  const actual = hosts(layout, jobs);
  const expected = predictions(turns);
  await sources(layout, turns);
  const replies = await actual;
  assert.equal(replies.length, jobs.length);
  let next = 0;
  for (const [i, turn] of turns.entries()) {
    for (const lang of langs) {
      const { native, browser } = replies[next++];
      turn.results[lang + " native"] = native;
      turn.results[lang + " browser"] = browser;
    }
    turn.outcome = check(turn.results, expected[i], turn.c.builds);
    if (process.env.LOX_TEST_TRACE && turn.i < 2) {
      console.log(JSON.stringify({ seed: turn.c.r.seed, i: turn.i, profile: turn.profile, expected: expected[i], results: turn.results }));
    }
  }
  return cases.flatMap(c => c.maps.map((park, map) => {
    const runs = turns.filter(t => t.c === c && t.i === map).map(t => t.outcome);
    const error = c.error && { status: c.refused ? "refused" : "unfinished", reason: c.error };
    const observed = error ?? combined(runs);
    return { seed: c.r.seed, map, ...observed };
  }));
}

// Count the park once. A completed comparison never masks a stop or
// specified difference under the other limit, in either profile order.
export function combined(runs) {
  return runs.find(t => t.status === "unfinished" || t.status === "refused")
    ?? runs.find(t => t.status === "different")
    ?? runs.find(t => t.status === "specified")
    ?? runs.find(t => t.status === "stopped")
    ?? runs[0];
}

const empty = { findings: [], gaps: [], passed: [], stopped: [], not_in_data: {} };
const stages = ["py source", "ts source", ...langs.flatMap(lang => [lang + " native", lang + " browser"])];

export function check(results, [source, wasm, ts, missing], builds) {
  for (const stage of stages) {
    const result = results[stage];
    if (!result?.report || result.error != null || result.report.problems?.length || result.refused) {
      const reason = result?.error ?? JSON.stringify(result?.report?.problems) ?? "no reply";
      const refused = result?.refused || result?.report?.problems?.length;
      return { status: refused ? "refused" : "unfinished", reason: stage + ": " + reason };
    }
    if (!Object.hasOwn(result, "reads") || !Object.keys(empty).every(key => Object.hasOwn(result.report, key))) {
      return { status: "unfinished", reason: stage + ": incomplete report" };
    }
  }
  let full, schema;
  for (const stage of stages) {
    const { report, reads } = results[stage];
    const [lang, host] = stage.split(" ");
    if (stage !== "py source") {
      const { problems, notes, tried, missing_tables } = report;
      const header = { problems, notes, tried, missing_tables };
      const expectedHeader = { problems: [], notes: [], tried: empty, missing_tables: undefined };
      if (!same(expectedHeader, header)) return difference(stage, expectedHeader, header);
    }
    if (host !== "source" && !same(builds[lang], report.builds)) {
      return difference(stage, builds[lang], report.builds, ".builds");
    }
    if (host === "browser" && !same(report, results[lang + " native"].report)) {
      return difference(stage, results[lang + " native"].report, report);
    }
    const expected = stage.endsWith(" source") ? source : ts && stage.startsWith("ts ") ? ts : wasm;
    const observed = project(report, reads);
    if (!same(expected, observed)) return difference(stage, expected, observed);
    // The schema report survives a stop, including when only some
    // spellings stop. Keep the entire diagnostics, even the target id.
    const diagnostics = report.findings.filter(f => f.rule === "schema.missing_target");
    const targets = Object.fromEntries(diagnostics.map(f => [f.key, f.found?.id]));
    if (!same(missing, targets)) return difference(stage, missing, targets, ".schema.targets");
    if (schema && !same(schema, diagnostics)) return difference(stage + " report", schema, diagnostics, ".schema");
    schema = diagnostics;
    if (!expected.stop) {
      const complete = { findings: report.findings, gaps: report.gaps, passed: report.passed,
        pass_readings: report.pass_readings ?? [], not_in_data: report.not_in_data };
      if (full && !same(complete, full)) return difference(stage + " report", full, complete);
      full = complete;
    }
  }
  if (ts?.stop) return { status: "specified", reason: "precision" };
  if (wasm.stop) return { status: source.stop ? "stopped" : "specified", reason: wasm.stop };
  return { status: "equal" };
}

function project(report, reads) {
  const { findings, gaps, passed, pass_readings = [], not_in_data, stopped } = report;
  if (stopped.length) {
    if (stopped.length !== 1 || stopped[0].rule !== "park.check" || reads !== null ||
        findings.some(f => f.rule !== "schema.missing_target") || gaps.length || passed.length ||
        pass_readings.length || Object.keys(not_in_data).length) {
      return { stop: "partial or invalid stop", report };
    }
    const { why } = stopped[0];
    const stop = /emit repeated partner/.test(why) ? "duplicate"
      : /whole number out of range|attempt to multiply with overflow/.test(why) ? "overflow" : why;
    const token = /emit repeated partner ("(?:[^"\\]|\\.)*")/.exec(why)?.[1];
    const partner = token && JSON.parse(token);
    const subject = /stopped at (?:slide )?(.+?)(?:\. |: )/.exec(why)?.[1];
    const schema = findings.map(({ key, subjects, property }) => ({ key, subjects, property }));
    return { stop, ...(partner ? { partner } : {}), subject, ...(schema.length ? { findings: schema } : {}) };
  }
  return {
    findings: findings.map(f => {
      const { key, subjects, measured, unit, at, property } = f;
      if (f.rule === "schema.missing_target") return { key, subjects, property };
      if (f.rule !== "park.check") return f;
      return { key, subjects, measured, unit, at, name: f.limit?.name, limit: f.limit?.value,
        comparison: f.limit?.comparison ?? "rounded" };
    }),
    gaps: gaps.map(({ rule, ...g }) => rule === "park.check" ? g : { rule, ...g }),
    passed, pass_readings, not_in_data, reads,
  };
}

function difference(stage, expected, actual, field = "") {
  if (expected && actual && typeof expected === "object" && typeof actual === "object") {
    for (const key of new Set([...Object.keys(expected), ...Object.keys(actual)])) {
      if (!same(expected[key], actual[key])) {
        return difference(stage, expected[key], actual[key], field + (Array.isArray(expected) ? "[]" : "." + key));
      }
    }
  }
  return { status: "different", stage, field, expected, actual };
}
