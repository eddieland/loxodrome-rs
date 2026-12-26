// Time the same compiled Python rules as a page and the native host run them.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../../page/core.mjs";
import { Rule, openMap } from "../../page/rules.mjs";

const folder = "target/try/bench/along";
const files = ["along_one", "along_five", "loop_one", "loop_five"];
const warm = 3;
const runs = Number(process.env.RUNS ?? 11);
assert(Number.isSafeInteger(runs) && runs >= 5);
const cases = [];
for (const [size, count] of [[16, 128], [256, 16], [4096, 2]]) {
  for (const lines of [1, 8]) {
    const bank = [];
    function side(name, right) {
      const per = size / lines;
      return Array.from({ length: lines }, (_, i) => {
        const id = name + i;
        const at = Array.from({ length: per + 1 }, (_, j) => {
          const k = per * i + j;
          const north = Math.round(2000 * Math.sin(k / 18) + (right ? 18000 + 5000 * Math.cos(k / 13) : 0));
          const east = 6000 * k + (right && k > 0 && k < size ? 1700 : 0);
          return [north, east];
        });
        bank.push({ id, at });
        return id;
      });
    }
    const left = side("l", false);
    const right = side("r", true);
    const stream = Array.from({ length: count }, (_, i) => ({ id: "s" + i, left, right }));
    const input = JSON.stringify({ bank, stream });
    writeFileSync(`${folder}/${size}-${lines}.json`, input);
    cases.push({ size, lines, count, input });
  }
}

function median(samples) {
  const values = samples.slice(warm).toSorted((a, b) => a - b);
  return (values[Math.floor(runs / 2)] + values[Math.floor((runs - 1) / 2)]) / 2;
}

const native = execFileSync("target/release/examples/along", [runs + warm, ...files],
  { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 }).trim().split("\n").map((line) => JSON.parse(line));
const core = await loadCore(readFileSync("page/engine.wasm"));
const schema = readFileSync(`${folder}/schema.json`, "utf8");
console.log(`${runs} runs after ${warm} warmups, median µs per stream`);
console.log("rule edges lines native wasm steps words");
for (const file of files) {
  const rule = new Rule(core, schema, readFileSync(`${folder}/${file}.wasm`));
  for (const { size, lines, count, input } of cases) {
    const [times, expected, steps, words] = native.shift();
    assert.equal(expected.findings.length, count);
    const map = openMap(core, schema, input);
    const samples = [];
    for (let i = 0; i < warm + runs; i++) {
      const start = performance.now();
      const said = rule.all();
      samples.push((performance.now() - start) * 1000);
      assert.deepEqual(said, expected);
    }
    core.drop_map(map);
    console.log(file, size, lines, ...[times, samples].map((all) => (median(all) / count).toFixed(2)), steps, words);
  }
  rule.close();
}
