// Both hosts judge with the same bytes. Only this driver generates maps and compares reports.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Rule, ask, openMap, report } from "../page/rules.mjs";
import { draw } from "./maps.mjs";

const seed = Number(process.env.SEED ?? 42);
const runs = Number(process.env.RUNS ?? 11);
assert(Number.isSafeInteger(seed) && seed >= 0 && seed < 2 ** 32, "SEED must be a 32-bit unsigned integer");
assert(Number.isSafeInteger(runs) && runs >= 5, "RUNS must be at least five");
const warm = 3;
const sizes = { small: 16, medium: 128, large: 1024 };
// Full reports from the original engine. Both hosts can make the same mistake.
const original = {
  small: "99f6c774acfa71432f7c7ad8e5ed0de36ae50f7d51bd5ea14630d64d417bd820",
  medium: "fee179874b51804ef35dabe049f1754887fce5f1d1ee06b74bd5d1aae20ca9ee",
  large: "4e8bb9a247660224934fb21d0c378373dabaaf74b0b1ff6374e55bf7d6875edb",
};
const files = ["slide_gap", "post_clear", "chute_steep", "post_near", "net_tested", "pit_size"]
  .map((name) => `target/bench/${name}.wasm`);
for (const [size, count] of Object.entries(sizes)) {
  const { rows, edit } = draw(seed, count);
  writeFileSync(`target/bench/${size}.json`, JSON.stringify(rows));
  writeFileSync(`target/bench/${size}.edit.json`, JSON.stringify(edit));
}

function median(values) {
  const sorted = values.toSorted((a, b) => a - b);
  return (sorted[Math.floor(sorted.length / 2)] + sorted[Math.floor((sorted.length - 1) / 2)]) / 2;
}

function show(host, size, samples) {
  const times = ["open", "judge", "edit"].map((name, i) => {
    const values = samples.slice(warm).map((row) => row[i]);
    const middle = median(values);
    const noise = median(values.map((ms) => Math.abs(ms - middle)));
    return `${name} ${middle.toFixed(3)} ± ${noise.toFixed(3)}`;
  });
  console.log(host, size, ...times);
  writeFileSync(`target/bench/${size}.${host}.json`, JSON.stringify(samples.slice(warm)));
}

console.log(`Seed ${seed}, ${runs} runs after ${warm} warmups, median ± MAD in ms`);
const native = execFileSync("target/release/examples/maps", [runs + warm, ...files], { encoding: "utf8" });
const core = await loadCore(readFileSync("page/engine.wasm"));
const schema = readFileSync("target/bench/schema.json", "utf8");
const rules = files.map((file) => new Rule(core, schema, readFileSync(file)));
for (const rule of rules) assert.deepEqual(rule.check(), []);

for (const [i, size] of Object.keys(sizes).entries()) {
  const path = `target/bench/${size}`;
  const input = readFileSync(`${path}.json`, "utf8");
  const edit = readFileSync(`${path}.edit.json`, "utf8");
  const bytes = readFileSync(`${path}.report.json`);
  const expected = JSON.parse(bytes);
  for (const answer of [expected[0], expected[2]]) {
    assert.deepEqual(answer.stopped, []);
    assert.deepEqual(answer.tried.stopped, []);
    assert(answer.findings.length && answer.gaps.length);
  }
  assert.notDeepEqual(expected[0], expected[2]);
  const samples = [];
  for (let j = 0; j < warm + runs; j++) {
    const start = performance.now();
    const map = openMap(core, schema, input);
    const opened = performance.now();
    const before = report(core, rules);
    const judged = performance.now();
    const changed = ask(core, "edit", edit);
    const edited = performance.now();
    samples.push([opened - start, judged - opened, edited - judged]);
    const after = report(core, rules);
    core.drop_map(map);
    assert.deepEqual([before, changed, after], expected);
  }
  const digest = createHash("sha256").update(bytes).digest("hex");
  if (seed === 42) {
    // The old bytes are still a useful independent check. Remove just the two
    // additive gap fields, after comparing the complete reports across hosts.
    for (const report of [expected[0], expected[2]]) {
      for (const gap of [...report.gaps, ...report.tried.gaps]) {
        assert.equal(gap.subjects[0], gap.subject);
        assert.equal(gap.key, [gap.rule, ...gap.subjects].join("/"));
        delete gap.key;
        delete gap.subjects;
      }
    }
    const legacy = createHash("sha256").update(JSON.stringify(expected)).digest("hex");
    assert.equal(legacy, original[size], `changed answers on ${size}`);
  }
  console.log(`${sizes[size] * 6} things, ${expected[0].findings.length} findings, ${expected[0].gaps.length} gaps, SHA-256 ${digest}`);
  show("native", size, JSON.parse(native.trim().split("\n")[i]));
  show("wasm", size, samples);
}
