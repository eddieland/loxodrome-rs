// Run an unchanged Python module against two builds of the page engine.
// Compare reports on the same bytes and check fuel and unrounded results.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { loadCore } from "../../page/core.mjs";
import { Rule, openMap } from "../../page/rules.mjs";

const [before, after, name, runs = "7"] = process.argv.slice(2);
const folder = "target/width";
const schema = readFileSync(`${folder}/schema.json`, "utf8");
const module = readFileSync(`${folder}/odd_width.wasm`);
const rows = readFileSync(`${folder}/${name}.json`, "utf8");
const hosts = [];
for (const file of [before, after]) {
  const core = await loadCore(readFileSync(file));
  const map = openMap(core, schema, rows);
  const rule = new Rule(core, schema, module);
  assert.deepEqual(rule.check(), []);
  hosts.push({ file, core, map, rule, samples: [] });
}
let expected;
for (let i = 0; i <= Number(runs); i++) {
  for (const host of hosts.reverse()) {
    const start = process.threadCpuUsage();
    const result = host.rule.all();
    const { user, system } = process.threadCpuUsage(start);
    if (i) host.samples.push((user + system) / 1000);
    assert.equal(result.gaps.length, 0);
    const digest = createHash("sha256").update(JSON.stringify(result)).digest("hex");
    expected ??= digest;
    assert.equal(digest, expected);
  }
}
const traces = [];
for (const { file, core, map, rule, samples } of hosts) {
  const hash = createHash("sha256");
  const bytes = Buffer.alloc(8);
  const trace = { ...core };
  const calls = { along_steps: 0, along_stat: 0 };
  for (const word of ["along_steps", "along_stat"]) {
    trace[word] = (...args) => {
      calls[word]++;
      const value = core[word](...args);
      bytes.writeDoubleLE(value);
      hash.update(bytes);
      return value;
    };
  }
  const watched = new Rule(trace, schema, module);
  const full = watched.all({ recordPasses: true });
  hash.update(JSON.stringify(full));
  assert(calls.along_stat > 0);
  assert.equal(calls.along_steps, 2 * calls.along_stat);
  traces.push(hash.digest("hex"));
  watched.close();
  rule.close();
  core.drop_map(map);
  console.log(name, file, samples.toSorted((a, b) => a - b)[Math.floor(samples.length / 2)], samples.join(","));
}
assert.equal(traces[0], traces[1]);
