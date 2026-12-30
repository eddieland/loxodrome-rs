// The literal SLOW is never a complete map value. A whole-text lookup
// alone cannot find it. Compare all verdicts, including explicit passes.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { judge } from "../page/index.mjs";
import { compiled, nativeReport } from "./same.mjs";

const schema = "target/signs.json";
const layout = readFileSync(schema, "utf8");
const map = "target/signs-map.json";
const sign = (id, words, part) => ({ id, words, part, geometry: [0, 0] });
const data = JSON.stringify({
  crs: "OGC:CRS84",
  sign: [
    sign("start", "SLOW!", "SLO"),
    sign("end", "GO SLOW", "LOW"),
    sign("both", "é🦆é", "é"),
    sign("inside", "雪🦆雪", "🦆"),
    sign("different", "e\u0301", "é"),
    sign("case", "slow", "Slow"),
    sign("empty", "", ""),
    sign("empty-part", "no", ""),
    sign("longer", "", "x"),
    sign("literal", "x.*y", ".*"),
    sign("not-regex", "xqy", ".*"),
    sign("null", "STOP", null),
    sign("at-limit", "🦆".repeat(1024), "🦆".repeat(1024)),
    sign("huge", "a".repeat(100000), ""),
    sign("unknown", undefined, ""),
    sign("unknown-part", ""),
    sign("limit", "é".repeat(2046) + "SLOW", "OW"),
    sign("over", "é".repeat(2046) + "SLOW!", "OW"),
    sign("huge-part", "aa", "a".repeat(100000)),
    sign("last", "GO SLOW!", "GO SLOW!"),
  ],
});
writeFileSync(map, data);
const reference = JSON.parse(execFileSync(".venv/bin/python", ["-c", `
import json, sys
from pathlib import Path
from example.judge import judge
from loxodrome.rules.load import Use
print(json.dumps(judge(Use(Path("tests/signs")), sys.stdin.read(), record_passes=True)))
`], { input: data }));
assert.deepEqual(reference.stopped, []);
assert.deepEqual(reference.gaps.map(g => [g.key, g.reason]), [
  ["sign.match/huge", "cannot_measure"],
  ["sign.match/huge-part", "cannot_measure"],
  ["sign.match/over", "cannot_measure"],
  ["sign.match/unknown", "missing_value"],
  ["sign.match/unknown-part", "missing_value"],
  ["sign.slow/huge", "cannot_measure"],
  ["sign.slow/over", "cannot_measure"],
  ["sign.slow/unknown", "missing_value"],
]);
assert.deepEqual(reference.findings.map(f => [f.key, f.measured]), [
  ["sign.match/at-limit", 7], ["sign.match/both", 7], ["sign.match/empty", 7], ["sign.match/empty-part", 7],
  ["sign.match/end", 5], ["sign.match/inside", 1], ["sign.match/last", 7],
  ["sign.match/limit", 5], ["sign.match/literal", 1], ["sign.match/start", 3],
  ["sign.slow/end", 1], ["sign.slow/last", 1], ["sign.slow/limit", 1], ["sign.slow/start", 1],
]);
for (const key of ["sign.match/different", "sign.match/longer", "sign.match/not-regex", "sign.match/null", "sign.slow/case"]) {
  assert.ok(reference.passed.includes(key));
}
for (const lang of ["py", "ts", "rs"]) {
  const files = ["slow", "match"].map(name => `target/sign_${name}.${lang}.wasm`);
  const expected = compiled(reference, ...files);
  const bytes = files.map(file => readFileSync(file));
  assert.deepEqual(JSON.parse(nativeReport(["--record-passes", schema, map, ...files])), expected, lang);
  assert.deepEqual(await judge(layout, data, bytes, { recordPasses: true }), expected, lang);
  const capped = spawnSync("target/debug/lox-judge", ["--rule-steps", "9000", schema, map, files[0]]);
  const result = JSON.parse(capped.stdout);
  assert.equal(result.gaps[0].reason, "budget");
  assert.deepEqual(result.findings, []);
}
