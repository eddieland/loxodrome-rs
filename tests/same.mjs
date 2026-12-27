// What Python says about a map, and whether somebody else says the same. For the tests of the page.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";

// Keep every verdict from the interpreted oracle. Independently identify
// the actual binaries under test, including rules that made no findings.
export function compiled(report, ...modules) {
  if (report.problems.length) return report;
  const builds = {};
  for (const module of modules) {
    const bytes = typeof module === "string" ? readFileSync(module) : module;
    const [section] = WebAssembly.Module.customSections(new WebAssembly.Module(bytes), "rule");
    const { id, version } = JSON.parse(new TextDecoder().decode(section)).rule;
    let hash = 0xcbf29ce484222325n;
    for (const byte of bytes) hash = BigInt.asUintN(64, (hash ^ BigInt(byte)) * 0x100000001b3n);
    builds[id] = { version, module: hash.toString(16).padStart(16, "0") };
    if (report.builds?.[id]) assert.equal(report.builds[id].version, version);
  }
  return { ...report, builds };
}

const sorted = (one) =>
  one && typeof one === "object" && !Array.isArray(one)
    ? Object.fromEntries(Object.keys(one).sort().map((key) => [key, sorted(one[key])]))
    : Array.isArray(one) ? one.map(sorted) : one;

export const same = (one, other) => JSON.stringify(sorted(one)) === JSON.stringify(sorted(other));

function completed(command, args, options) {
  const result = spawnSync(command, args, options);
  assert.ok(result.stdout?.length, String(result.stderr ?? result.error));
  assert.equal(result.status, JSON.parse(result.stdout).findings.length ? 4 : 0, String(result.stderr));
  return result.stdout;
}

export const python = (...files) =>
  JSON.parse(completed(".venv/bin/python", ["-m", "example.judge", ...files], { encoding: "utf8" }));

export const nativeReport = (args, options = {}) => completed("target/debug/lox-judge", args, options);
