// The literal SLOW is never a complete map value. A whole-text lookup
// alone cannot find it. Compare all verdicts, including explicit passes.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { judge } from "../page/index.mjs";
import { loadCore } from "../page/core.mjs";
import { openMap, report } from "../page/rules.mjs";
import { reference as inNode } from "./reference.mjs";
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
    sign("over-part", "", "🦆".repeat(1024) + "!"),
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
  ["sign.match/over-part", "cannot_measure"],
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
const core = await loadCore(readFileSync("page/engine.wasm"));
const opened = openMap(core, layout, data);
const rules = [];
for (const name of ["slow", "match"]) {
  const said = JSON.parse(readFileSync(`target/sign_${name}.ts.json`));
  rules.push(await inNode(core, JSON.parse(layout), said, `tests/signs/rules/sign_${name}.ts`, []));
}
const actual = report(core, rules, "", [], { recordPasses: true });
assert.deepEqual({ ...actual, builds: reference.builds }, reference);
for (const rule of rules) rule.close();
// A literal receiver must check its argument too, even if a match is impossible.
const source = readFileSync("tests/signs/rules/sign_slow.ts", "utf8").replace("../kinds.ts", "../tests/signs/kinds.ts");
for (const method of ["includes", "startsWith", "endsWith"]) {
  const file = `target/sign_${method}.ts`;
  writeFileSync(file, source.replace('sign.words.includes("SLOW")', `"SLOW".${method}(sign.words)`));
  const said = JSON.parse(readFileSync("target/sign_slow.ts.json"));
  const reversed = await inNode(core, JSON.parse(layout), said, file, []);
  assert.deepEqual(reversed.all().gaps, reference.gaps.filter(gap => gap.rule === "sign.slow"));
  reversed.close();
}
core.drop_map(opened);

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

// The page has no native fuel meter. Even a short search must debit the
// compiled rule's own 200 million steps. Keep the examples cheap.
const slow = readFileSync("tests/signs/rules/sign_slow.py", "utf8");
const loop = slow.replace("    return Measured(", `    words = sign.words
    if words == "repeat":
        for _ in range(25000):
            if "repeat" not in words:
                return Measured(0).at(sign.place())
    return Measured(`);
const built = new WebAssembly.Module(readFileSync("target/sign_slow.py.wasm"));
const [declaration] = WebAssembly.Module.customSections(built, "rule");
const fuel = "target/sign_fuel";
writeFileSync(fuel + ".py", loop);
writeFileSync(fuel + ".json", new Uint8Array(declaration));
execFileSync("target/debug/lox-compile", [fuel + ".py", fuel + ".json", fuel + ".wasm"]);
const rows = JSON.stringify({ crs: "OGC:CRS84", sign: [sign("A", "repeat", "")] });
writeFileSync(fuel + ".map.json", rows);
const native = spawnSync("target/debug/lox-judge", [schema, fuel + ".map.json", fuel + ".wasm"]);
const page = await judge(layout, rows, [readFileSync(fuel + ".wasm")]);
for (const result of [JSON.parse(native.stdout), page]) {
  assert.match(result.stopped[0].why, /ran out of steps/);
  assert.deepEqual(result.findings, []);
}
