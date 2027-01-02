// Time the same modules as a page and the native host run them.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../../page/core.mjs";
import { Rule, openMap } from "../../page/rules.mjs";

const folder = "target/try/bench/along";
const clearance = ["along_one", "along_five", "loop_one", "loop_five", "paired_one", "paired_five"];
const warm = 3;
const runs = Number(process.env.RUNS ?? 11);
assert(Number.isSafeInteger(runs) && runs >= 5);
const core = await loadCore(readFileSync("page/engine.wasm"));
const schema = readFileSync(`${folder}/schema.json`, "utf8");
console.log(`${runs} runs after ${warm} warmups, median µs per stream`);
console.log("plan rule edges lines native wasm steps words");

// Millimeters except tilt (parts per thousand). Both splits draw the same banks.
// Eight edges fall 1,250 mm. Exactly 5 m leaves about 0.514 of the last
// edge (196 mm of fall) outside the window.
const survey = {
  //             16    256   4096 edges
  fall_drawn:    [1250, 1250, 1250],
  fall_over:     [1149, 1149, 1149],
  fall_change:   [1149, 1149, 1149],
  within_five:   [1149, 1149, 1149],
  within_hundred: [2233, 20151, 20151],
  bump_drawn:    [13, 13, 13],
  tilt_sample:   [84, 91, 90],
  both_sample:   [2672, 9351, 9351],
  rise_max:      [61, 61, 61],
  rise_width:    [778, 724, 724],
};
for (const plan of ["straight", "winding"]) compare(plan, clearance);
compare("survey", Object.keys(survey));

function compare(plan, files) {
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
            if (plan === "survey") {
              // A steeper stretch at the head, then a steady fall. Keep
              // the same height on both copies of a join between lines.
              const extra = [89, 27, 0, 0, 0, 0, 0, -27, -89][k] ?? 0;
              const height = extra - 134 * k;
              const width = Math.round(8000 + 2000 * Math.sin(k / 4));
              return [6000 * k, right ? width : 0, right ? height - 60 : height];
            }
            // The foot stays inside a straight opposite bank. Each left
            // edge has affine clearance and its turns are all drawn. The
            // old loop can answer all five questions on this control.
            if (plan === "straight") {
              const north = right ? -14000 : 1000 * Math.min(k % 16, 16 - k % 16);
              return [6000 * k + (right ? (k === 0 ? -1700 : 1700) : 0), north, 0];
            }
            const north = Math.round(2000 * Math.sin(k / 18) + (right ? 18000 + 5000 * Math.cos(k / 13) : 0));
            const east = 6000 * k + (right && k > 0 && k < size ? 1700 : 0);
            return [east, north, 0];
          });
          bank.push({ id, geometry: at });
          return id;
        });
      }
      const left = side("l", false);
      const right = side("r", true);
      const stream = Array.from({ length: count }, (_, i) => ({ id: "s" + i, left, right }));
      const input = JSON.stringify({ crs: "OGC:CRS84", bank, stream });
      writeFileSync(`${folder}/${size}-${lines}.json`, input);
      cases.push({ size, lines, count, input });
    }
  }

  const native = execFileSync("target/release/examples/along", [runs + warm, ...files],
    { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 }).trim().split("\n").map((line) => JSON.parse(line));
  const control = new Map();
  for (const file of files) {
    const rule = new Rule(core, schema, readFileSync(`${folder}/${file}.wasm`));
    for (const { size, lines, count, input } of cases) {
      const [times, expected, steps, words] = native.shift();
      assert.equal(expected.findings.length, count);
      if (plan === "straight" && !file.startsWith("paired")) {
        const key = [file.split("_")[1], size, lines].join("/");
        const answers = expected.findings.map(({ measured, at }) => [measured, at]);
        if (file.startsWith("along")) control.set(key, answers);
        else assert.deepEqual(answers, control.get(key), key);
      }
      if (plan === "survey") {
        if (file === "fall_over" || file === "fall_change") {
          const key = [size, lines].join("/");
          const answers = expected.findings.map(({ measured, at }) => [measured, at]);
          if (file === "fall_over") control.set(key, answers);
          else assert.deepEqual(answers, control.get(key), key);
        }
        const answer = survey[file][[16, 256, 4096].indexOf(size)];
        for (const { measured } of expected.findings) assert.equal(measured, answer, file);
      }
      const map = openMap(core, schema, input);
      const samples = [];
      for (let i = 0; i < warm + runs; i++) {
        const start = performance.now();
        const said = rule.all();
        samples.push((performance.now() - start) * 1000);
        assert.deepEqual(said, expected);
      }
      core.drop_map(map);
      console.log(plan, file, size, lines, ...[times, samples].map((all) => (median(all) / count).toFixed(2)), steps, words);
    }
    rule.close();
  }
}

function median(samples) {
  const values = samples.slice(warm).toSorted((a, b) => a - b);
  return (values[Math.floor(runs / 2)] + values[Math.floor((runs - 1) / 2)]) / 2;
}
