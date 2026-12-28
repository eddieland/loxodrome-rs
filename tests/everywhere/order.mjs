// Check combined reports too. A single rule never compares different rule ids.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { resolve } from "node:path";
import { compiled, nativeReport } from "../same.mjs";
import { chromium } from "./chromium.mjs";

const folder = "target/everywhere/order";
const schema = folder + "/schema.json", map = folder + "/map.json";
const source = JSON.parse(execFileSync(".venv/bin/python", ["-B", "-m", "tests.everywhere.order"]));
assert.deepEqual(source.findings.map(f => f.key), ["park.Ｚ/S", "park.🌳/S"]);
assert.deepEqual(source.gaps.map(g => g.key), ["park.Ｚ/T", "park.🌳/T"]);
const paths = [0, 1].map(i => folder + "/rules/word" + i + ".wasm");
const expected = compiled(source, ...paths);
const park = readFileSync(map, "utf8");
const dir = mkdtempSync(resolve("target/order-"));
try {
  const groups = [paths, paths.toReversed()].map(([path, other]) => {
    const native = JSON.parse(nativeReport(["--record-passes", schema, map, path, other]));
    assert.deepEqual(native, expected);
    return { path, other, cases: [{ profile: "", park }] };
  });
  const replies = await chromium(dir, readFileSync(schema, "utf8"), groups);
  assert.deepEqual(replies, [{ report: expected }, { report: expected }]);
} finally {
  rmSync(dir, { recursive: true, force: true });
}
