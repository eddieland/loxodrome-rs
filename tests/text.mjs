// The literal SLOW is never a complete map value. A whole-text lookup
// alone cannot find it. Compare all verdicts, including explicit passes.
import "./engine.mjs";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { judge } from "../page/index.mjs";
import { loadCore } from "../page/core.mjs";
import { openMap, report } from "../page/rules.mjs";
import { reference as inNode } from "./reference.mjs";
import { compiled, nativeReport } from "./same.mjs";

const schema = "target/notices.json";
const layout = readFileSync(schema, "utf8");
const map = "target/notices-map.json";
const notice = (id, words, part) => ({ id, words, part, geometry: [0, 0] });
const data = JSON.stringify({
  crs: "OGC:CRS84",
  notice: [
    notice("start", "SLOW!", "SLO"),
    notice("end", "GO SLOW", "LOW"),
    notice("both", "é🦆é", "é"),
    notice("inside", "雪🦆雪", "🦆"),
    notice("different", "e\u0301", "é"),
    notice("case", "slow", "Slow"),
    notice("empty", "", ""),
    notice("empty-part", "no", ""),
    notice("longer", "", "x"),
    notice("literal", "x.*y", ".*"),
    notice("not-regex", "xqy", ".*"),
    notice("null", "STOP", null),
    notice("at-limit", "🦆".repeat(1024), "🦆".repeat(1024)),
    notice("huge", "a".repeat(100000), ""),
    notice("unknown", undefined, ""),
    notice("unknown-part", ""),
    notice("limit", "é".repeat(2046) + "SLOW", "OW"),
    notice("over", "é".repeat(2046) + "SLOW!", "OW"),
    notice("huge-part", "aa", "a".repeat(100000)),
    notice("over-part", "", "🦆".repeat(1024) + "!"),
    notice("last", "GO SLOW!", "GO SLOW!"),
  ],
});
writeFileSync(map, data);
const reference = JSON.parse(execFileSync(".venv/bin/python", ["-c", `
import json, sys
from pathlib import Path
from example.judge import judge
from loxodrome.rules.load import Use
print(json.dumps(judge(Use(Path("tests/notices")), sys.stdin.read(), record_passes=True)))
`], { input: data }));
assert.deepEqual(reference.stopped, []);
assert.deepEqual(reference.gaps.map(g => [g.key, g.reason]), [
  ["notice.match/huge", "cannot_measure"],
  ["notice.match/huge-part", "cannot_measure"],
  ["notice.match/over", "cannot_measure"],
  ["notice.match/over-part", "cannot_measure"],
  ["notice.match/unknown", "missing_value"],
  ["notice.match/unknown-part", "missing_value"],
  ["notice.slow/huge", "cannot_measure"],
  ["notice.slow/over", "cannot_measure"],
  ["notice.slow/unknown", "missing_value"],
]);
assert.deepEqual(reference.findings.map(f => [f.key, f.measured]), [
  ["notice.match/at-limit", 7], ["notice.match/both", 7], ["notice.match/empty", 7], ["notice.match/empty-part", 7],
  ["notice.match/end", 5], ["notice.match/inside", 1], ["notice.match/last", 7],
  ["notice.match/limit", 5], ["notice.match/literal", 1], ["notice.match/start", 3],
  ["notice.slow/end", 1], ["notice.slow/last", 1], ["notice.slow/limit", 1], ["notice.slow/start", 1],
]);
for (const key of ["notice.match/different", "notice.match/longer", "notice.match/not-regex", "notice.match/null", "notice.slow/case"]) {
  assert.ok(reference.passed.includes(key));
}
const core = await loadCore(readFileSync("page/engine.wasm"));
const opened = openMap(core, layout, data);
const rules = [];
for (const name of ["slow", "match"]) {
  const said = JSON.parse(readFileSync(`target/notice_${name}.ts.json`));
  rules.push(await inNode(core, JSON.parse(layout), said, `tests/notices/rules/notice_${name}.ts`, []));
}
const actual = report(core, rules, "", [], { recordPasses: true });
assert.deepEqual({ ...actual, builds: reference.builds }, reference);
for (const rule of rules) rule.close();
// A literal receiver must check its argument too, even if a match is impossible.
const source = readFileSync("tests/notices/rules/notice_slow.ts", "utf8").replace("../kinds.ts", "../tests/notices/kinds.ts");
for (const method of ["includes", "startsWith", "endsWith"]) {
  const file = `target/notice_${method}.ts`;
  writeFileSync(file, source.replace('notice.words.includes("SLOW")', `"SLOW".${method}(notice.words)`));
  const said = JSON.parse(readFileSync("target/notice_slow.ts.json"));
  const reversed = await inNode(core, JSON.parse(layout), said, file, []);
  assert.deepEqual(reversed.all().gaps, reference.gaps.filter(gap => gap.rule === "notice.slow"));
  reversed.close();
}
core.drop_map(opened);

for (const lang of ["py", "ts", "rs"]) {
  const files = ["slow", "match"].map(name => `target/notice_${name}.${lang}.wasm`);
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
// compiled rule's budget. One search past the limit is enough.
const searches = Math.floor(200_000_000 / 8_192) + 1;
const slow = readFileSync("tests/notices/rules/notice_slow.py", "utf8");
const loop = slow.replace("    return Measured(", `    words = notice.words
    if words == "repeat":
        for _ in range(${searches}):
            if "repeat" not in words:
                return Measured(0).at(notice.place())
    return Measured(`);
const built = new WebAssembly.Module(readFileSync("target/notice_slow.py.wasm"));
const [declaration] = WebAssembly.Module.customSections(built, "rule");
const fuel = "target/notice_fuel";
writeFileSync(fuel + ".py", loop);
writeFileSync(fuel + ".json", new Uint8Array(declaration));
execFileSync("target/debug/lox-compile", [fuel + ".py", fuel + ".json", fuel + ".wasm"]);
const rows = JSON.stringify({ crs: "OGC:CRS84", notice: [notice("A", "repeat", "")] });
writeFileSync(fuel + ".map.json", rows);
const native = spawnSync("target/debug/lox-judge", [schema, fuel + ".map.json", fuel + ".wasm"]);
const page = await judge(layout, rows, [readFileSync(fuel + ".wasm")]);
for (const result of [JSON.parse(native.stdout), page]) {
  assert.match(result.stopped[0].why, /ran out of steps/);
  assert.deepEqual(result.findings, []);
}
