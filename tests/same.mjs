// What Python says about a map, and whether somebody else says the same. For the tests of the page.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";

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
