// One cold judgement after loading the schema, examples and map.
// node bench/links.mjs cycle 1000000 5
import assert from "node:assert/strict";
import { readFileSync as read } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { openMap, Rule } from "../page/rules.mjs";

const [operation, size, times = "1"] = process.argv.slice(2);
const path = "target/links/";
const core = await loadCore(read("page/engine.wasm"));
const layout = read(path + "schema.json", "utf8");
const rule = new Rule(core, layout, read(path + operation + "-" + times + ".wasm"));
assert.deepEqual(rule.check(), []);
const map = openMap(core, layout, read(path + operation + "-" + size + ".json", "utf8"));
const start = performance.now();
let answer, stopped;
try {
  answer = rule.all({recordPasses: true});
} catch (error) {
  stopped = error.message;
}
const ms = performance.now() - start;
if (answer) assert.equal(answer.findings[0]?.measured, Number(size));
console.log({ operation, size, times, ms, guestBytes: rule.memory.buffer.byteLength,
              peakKiB: process.resourceUsage().maxRSS, count: answer?.findings[0]?.measured, stopped });
rule.close();
core.drop_map(map);
