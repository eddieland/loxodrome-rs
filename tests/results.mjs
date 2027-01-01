// All three compilers, both WebAssembly hosts, Python and the piece reader.
import "./pieces-engine.mjs";
import "./tools.mjs";
import { compiled, nativeReport } from "./same.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Rule, openMap, report } from "../page/rules.mjs";
import { Pieces } from "../page/pieces.mjs";
import { readKey } from "./keys.ts";

const core = await loadCore(readFileSync("page/pieces.wasm"));
const layout = readFileSync("target/park.json", "utf8");
const single = "tests/park/single.json";
const original = openMap(core, layout, readFileSync(single, "utf8"));
for (const lang of ["py", "rs", "ts"]) {
  const path = `target/post_near.${lang}.wasm`;
  const native = JSON.parse(nativeReport(["target/park.json", single, path]));
  assert.deepEqual(native.findings.map(f => f.key), ["post.near/S/P"]);
  assert.deepEqual(native.gaps, []);
  const rule = new Rule(core, layout, readFileSync(path));
  core.select(original);
  assert.deepEqual(report(core, [rule]), native);
  rule.close();
}
core.drop_map(original);

const randomRows = execFileSync(".venv/bin/python", ["-m", "tests.test_results", "--keys"], { encoding: "utf8" });
const randomMap = openMap(core, layout, randomRows);
const file = "tests/park/results.json";
const rows = readFileSync(file, "utf8");
const map = openMap(core, layout, rows);
for (const path of ["", "tests/park/room.toml"]) {
  const profile = path ? readFileSync(path, "utf8") : "";
  const expected = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.test_results", ...(path ? [path] : [])]));
  assert.deepEqual(expected.stopped, []);
  assert.equal(expected.findings.filter(f => f.rule === "post.room").length, path ? 3 : 2);
  assert.deepEqual(expected.gaps.map(g => g.key), ["chute.grade/upright", "chute.grade/wet", "post.near/L/R", "post.near/L/T"]);
  for (const lang of ["py", "rs", "ts"]) {
    const files = ["post_near", "post_room", "chute_grade"].map(name => `target/${name}.${lang}.wasm`);
    const modules = files.map(f => readFileSync(f));
    const built = compiled(expected, ...modules);
    const args = [...(path ? ["--profile", path] : []), "target/park.json", file, ...files];
    assert.deepEqual(JSON.parse(nativeReport(args)), built);
    const rules = modules.map(bytes => new Rule(core, layout, bytes, [], { profile }));
    core.select(map);
    assert.deepEqual(report(core, rules, profile), built);
    assert.deepEqual(report(core, rules, profile), built);
    if (!path) {
      core.select(randomMap);
      const { findings, gaps } = report(core, rules);
      assert.equal(findings.length, 129);
      assert.equal(gaps.length, 1);
      for (const { key, rule, subjects, property } of [...findings, ...gaps]) {
        if (rule.startsWith("schema.")) {
          assert.deepEqual(readKey(key), [rule, subjects, [property]]);
          continue;
        }
        const split = rule === "post.room" ? 1 : 2;
        assert.deepEqual(readKey(key), [rule, subjects.slice(0, split), subjects.slice(split)]);
      }
    }
    for (const rule of rules) rule.close();
    const worker = new Pieces(core, layout, modules, { profile });
    const { plan, rows: parts } = worker.cut(rows, [[100000], [0]]);
    const replies = plan.pieces.map((piece, i) => worker.work(piece, parts[i]));
    const { jobs, report: joined } = worker.join(plan, replies.reverse());
    assert.deepEqual(joined, built);
    for (const id of ["upright", "wet"]) assert.equal(jobs.find(j => j.first === id).status, "no_verdict");
    const missing = worker.join(plan, []).report.gaps.filter(g => g.subjects[0] === "L");
    assert.deepEqual(missing.map(g => [g.key, g.subjects]), [["post.near/L/R", ["L","R"]], ["post.near/L/T", ["L","T"]]]);
    worker.close();
  }
}
core.drop_map(map);
core.drop_map(randomMap);
console.log("Single, multiple and withheld answers agree across hosts and profiles");
