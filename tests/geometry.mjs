// Compare rules for required and optional surveys, including incomplete searches.
import "./engine.mjs";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { judge } from "../page/index.mjs";
import { ask, openMap } from "../page/rules.mjs";
import { compiled, nativeReport } from "./same.mjs";

const schema = "target/survey.json";
const read = file => readFileSync(file, "utf8");
const profile = "tests/survey/check.toml";
const layoutFormat = JSON.parse(read(schema)).format;
assert.equal(layoutFormat, 3);
// Native and page hosts expose the same word list to compiled guests.
// They cannot run a nested judgement or reset a failed read.
const core = await loadCore(readFileSync("page/engine.wasm"));
const words = ask(core, "words");
for (const hostOnly of ["begin", "select", "judge_begin", "judge_at", "judge_said", "read_status", "set_optional_drawings"]) {
  assert.ok(!words.includes(hostOnly), hostOnly);
}
// A word must trap before returning a bad height, even when called
// directly from WebAssembly. Only the host may inspect the failure.
const map = openMap(core, read(schema), read("tests/survey/data/repair.json"));
core.begin(0, -1);
assert.equal(core.drawing_state(0, 0), 1);
const path = core.geometry_of(0, 0, 1);
const first = core.geometry_vertex(path, 0);
assert.throws(() => core.vertex_height(first, 1), WebAssembly.RuntimeError);
assert.equal(core.read_status(), 1);
core.begin(2, -1);
assert.throws(() => core.vertex_height(first, 1), WebAssembly.RuntimeError);
assert.equal(core.read_status(), 2);
core.begin(2, -1);
assert.equal(core.vertex_height(core.geometry_vertex(core.geometry_of(2, 0, 1), 0), 1), 1700000);
core.drop_map(map);

// A probe does not create a view or block a read. An omitted drawing
// cannot be mistaken for an explicit null, even by a guest ignoring -1.
const benches = openMap(core, read(schema), JSON.stringify({
  crs: "OGC:CRS84",
  bench: [{ id: "A" }, { id: "B", geometry: null }, { id: "C", geometry: [0, 0] }],
}));
const column = JSON.parse(read(schema)).kinds.find(k => k.name === "bench").properties[0].number;
for (const [row, state] of [[0, -1], [1, 0], [2, 1]]) {
  core.begin(row, -1);
  assert.equal(core.drawing_state(row, column), state);
  assert.equal(core.drawing_state(row, -1), state);
  assert.equal(core.read_status(), 0);
  if (state < 0) {
    assert.throws(() => core.geometry_of(row, column, 3), WebAssembly.RuntimeError);
    assert.equal(core.read_status(), 1);
  } else {
    assert.equal(core.geometry_of(row, column, 3) === -1, state === 0);
    assert.equal(core.read_status(), 0);
  }
}
core.drop_map(benches);

const reference = `
from pathlib import Path
from example.judge import judge
from loxodrome.rules.load import Use
import sys, json
profile = Path(sys.argv[2]).read_text() if len(sys.argv) > 2 else ""
print(json.dumps(judge(Use(Path("tests/survey")), Path(sys.argv[1]).read_text(), profile, record_passes=True)))
`;
for (const name of ["park", "repair", "partial", "drawn"]) {
  const path = "tests/survey/data/" + name + ".json";
  for (const override of [false, true]) {
    const expected = JSON.parse(execFileSync(".venv/bin/python", ["-c", reference, path, ...(override ? [profile] : [])]));
    assert.deepEqual(expected.stopped, []);
    assert.deepEqual(expected.problems, []);
    if (name === "repair") {
      const schemaChecks = expected.findings.filter(f => f.rule === "schema.height");
      assert.deepEqual(schemaChecks.map(f => f.severity), override ? ["error", "info"] : ["warning", "warning"]);
      assert.equal(expected.findings.length, 4);
      assert.deepEqual(expected.gaps.map(g => [g.key, g.cause]), [
        ["chute.drop/rare%2F%40%25", schemaChecks[0].key],
        ["chute.drop/short", schemaChecks[1].key],
        ["chute.exit/rare%2F%40%25", schemaChecks[0].key],
      ]);
      assert.equal(schemaChecks[0].measured, 2);
      assert.equal(schemaChecks[0].at.lon_ndeg, 150000);
    } else if (name === "drawn") {
      assert.deepEqual(expected.findings.map(f => f.key), ["edging.close/A@B"]);
      const [close] = expected.findings;
      assert.deepEqual([close.measured, close.unit, close.limit.value], [1000, "mm", 2000]);
      assert.deepEqual(close.at, { lon_ndeg: 0, lat_ndeg: 0 });
      assert.deepEqual(expected.passed, ["bench.drawn/E", "bench.lawn/E", "edging.close/C@D"]);
      assert.deepEqual(expected.gaps, []);
    } else if (name === "partial") {
      assert.deepEqual(expected.findings.map(f => f.key), ["bench.lawn/D", "edging.close/A@B"]);
      assert.deepEqual(expected.passed, ["bench.drawn/D", "bench.drawn/P", "walk.peak/I"]);
      assert.deepEqual(expected.gaps.map(g => [g.key, g.reason, g.about]), [
        ["bench.lawn/E", "missing_value", "E"],
        ["bench.lawn/P", "missing_value", "H"],
        ["edging.close/B", "missing_value", "C"],
        ["edging.close/C", "missing_value", "geometry"],
        ["walk.peak/J", "missing_height", "J"],
        ["walk.peak/K", "missing_value", "path"],
      ]);
    } else {
      assert.deepEqual(expected.findings.map(f => f.key), ["chute.drop/oak"]);
    }
    for (const lang of ["rs", "ts", "py"]) {
      const modules = ["chute_drop", "chute_exit", "edging_close", "bench_lawn", "bench_drawn", "walk_peak"].map(rule => "target/" + rule + "." + lang + ".wasm");
      const bytes = modules.map(file => readFileSync(file));
      for (const code of bytes) {
        const wasm = new WebAssembly.Module(code);
        const [header] = WebAssembly.Module.customSections(wasm, "rule");
        const section = JSON.parse(new TextDecoder().decode(header));
        assert.equal(section.format, 4);
        assert.ok(section.rule.limit);
        assert.equal(section.rule.verdict, undefined);
        assert.equal(section.words_of_core, 3);
        assert.equal(section.requires_optional_drawings, true);
        assert.equal(section.needs, undefined);
        if (section.rule.kind === "chute") assert.ok(section.reads.includes("vertex_height"));
      }
      const native = nativeReport(["--record-passes", ...(override ? ["--profile", profile] : []), schema, path, ...modules]);
      assert.deepEqual(JSON.parse(native), compiled(expected, ...bytes), lang + " on native");
      const page = await judge(read(schema), read(path), bytes, { recordPasses: true, profile: override ? read(profile) : "" });
      assert.deepEqual(page, compiled(expected, ...bytes), lang + " on the page");
    }
  }
}
for (const crs of [undefined, "EPSG:4326", { flat: "park.shed" }]) {
  const refused = await judge(read(schema), JSON.stringify({ crs, chute: [{}] }), []);
  assert.equal(refused.problems.length, 1);
  assert.ok(refused.problems[0].fatal);
  assert.equal(refused.findings.length, 0);
  assert.match(refused.problems[0].text, typeof crs === "object" ? /not built yet/ : /OGC:CRS84/);
}
// A previous rule cannot bind even if its remaining imports are available.
const old = readFileSync("target/chute_drop.py.wasm");
const format = Buffer.from('"format":4');
const start = old.indexOf(format);
assert.ok(start >= 0);
old[start + format.length - 1] = 50;
const mismatch = await judge(read(schema), read("tests/survey/data/park.json"), [old]);
const reason = "Rule format 2 is unsupported, rebuild for format 4.";
assert.deepEqual(mismatch.stopped.map(r => r.why), [reason]);
const file = "target/old-park.wasm";
writeFileSync(file, old);
const refused = spawnSync("target/debug/lox-judge", [schema, "tests/survey/data/park.json", file], { encoding: "utf8" });
assert.equal(refused.status, 1);
assert.equal(refused.stderr, "");
assert.deepEqual(JSON.parse(refused.stdout).stopped.map(r => r.why), [file + ": " + reason]);
assert.deepEqual(mismatch.findings, []);
console.log("The three park compilers agree with Python on the native host and the page.");
