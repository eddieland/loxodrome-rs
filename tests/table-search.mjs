// Run this separately with the original rule API to reproduce the unsafe pass.
import "./engine.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { judge } from "../page/index.mjs";

const dir = "target/search";
for (const name of ["null", "omitted", "strict", "recover", "legacy"]) {
  const { layout, rows, native } = JSON.parse(execFileSync("uv", [
    "run", "--locked", "--package", "loxodrome", "--all-extras", "python", "tests/test_table_search.py", dir, name,
  ]));
  const module = readFileSync(dir + "/post_room.wasm");
  const page = await judge(layout, JSON.stringify(rows), [module], { recordPasses: true });
  for (const report of [page, native]) {
    assert.deepEqual(report.passed, [], name);
    assert.deepEqual(report.findings, [], name);
    assert.deepEqual(report.gaps.map(g => [g.key, g.reason, g.about]), [["post.room/A", "missing_value", "Z"]], name);
  }
}
