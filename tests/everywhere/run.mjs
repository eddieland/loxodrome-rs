// One case is one program on one park, including both limits and all hosts.
import assert from "node:assert/strict";
import { mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { build, folder, json } from "./build.mjs";
import { compare } from "./compare.mjs";
import { generate, park } from "./generate.mjs";

const { values } = parseArgs({ options: {
  seed: { type: "string", default: "0" }, count: { type: "string", default: "256" },
  built: { type: "boolean" }, json: { type: "string" }, replay: { type: "string" },
  shrink: { type: "string" }, regressions: { type: "boolean" }, ordinary: { type: "boolean" },
} });
const seed = Number(values.seed), count = Number(values.count);
assert.ok(Number.isInteger(seed) && seed >= 0 && Number.isInteger(count) && count > 0 && seed + count <= 2 ** 32);
const now = performance.now();
const counts = () => ({ equal: 0, stopped: 0, specified: 0, different: 0, refused: 0, unfinished: 0, first: null, reasons: {} });
const summary = { ...counts(), seconds: [] };
const save = (path, data) => writeFileSync(path, JSON.stringify(data, null, 2) + "\n");
mkdirSync(folder, { recursive: true });

function batch(start, size) {
  const programs = [];
  for (let offset = 0; offset < size; offset += 8) {
    const r = generate(start + offset / 8);
    const maps = Array.from({ length: Math.min(size - offset, 8) }, (_, i) => park(r, i));
    programs.push({ r, maps });
  }
  return programs;
}

function regressions() {
  const examples = readdirSync(import.meta.dirname).filter(name => name.endsWith(".case.json")).sort();
  return examples.map(name => {
    const item = json(join(import.meta.dirname, name));
    return { r: item.r, maps: [item.park], fixed: true };
  });
}

function record(summary, programs, results) {
  for (const result of results) {
    const { seed, map, status, reason } = result;
    summary[status]++;
    if (reason) summary.reasons[reason] = (summary.reasons[reason] ?? 0) + 1;
    if (status === "different") {
      summary.first ??= result;
      const { r, maps, fixed } = programs.find(p => p.r.seed === seed);
      const path = `${folder}/failure-${fixed ? "fixed-" : ""}${seed}-${map}.json`;
      save(path, { r, park: maps[map] });
      if (summary.different <= 12) console.error(result, path);
    }
  }
  if (summary.different || summary.refused || summary.unfinished) process.exitCode = 1;
}

// Share one toolchain and one browser launch, keeping fixed replays out of
// the generated case count. Both groups must finish and pass independently.
async function run(programs, fixed = []) {
  const start = performance.now();
  const size = programs.reduce((n, p) => n + p.maps.length, 0);
  if (fixed.length) summary.regressions = counts();
  let results;
  try {
    const built = await build([...programs, ...fixed], { built: values.built });
    results = await compare(built);
    assert.equal(results.length, size + fixed.length);
  } catch (error) {
    console.error(error);
    const reason = "batch: " + error.message.slice(0, 240);
    results = Array(size + fixed.length).fill({ status: "unfinished", reason });
  }
  record(summary, programs, results.slice(0, size));
  if (fixed.length) record(summary.regressions, fixed, results.slice(size));
  const seconds = (performance.now() - start) / 1000;
  summary.seconds.push(+seconds.toFixed(3));
  console.log(`Seed ${programs[0].r.seed}, ${size} cases${fixed.length ? " + " + fixed.length + " replays" : ""} in ${seconds.toFixed(2)} s`);
}

if (values.shrink) {
  const { shrink } = await import("./shrink.mjs");
  await shrink(values.shrink);
} else {
  if (values.regressions) {
    await run(regressions());
  } else if (values.replay) {
    const item = json(values.replay);
    await run([{ r: item.r, maps: [item.park] }]);
  } else {
    for (let offset = 0; offset < count; offset += 256) {
      const programs = batch(seed + offset / 8, Math.min(count - offset, 256));
      await run(programs, values.ordinary && !offset ? regressions() : []);
    }
  }
  const times = summary.seconds.toSorted((a, b) => a - b);
  if (times.length) {
    const mid = Math.floor(times.length / 2);
    const median = times.length % 2 ? times[mid] : (times[mid - 1] + times[mid]) / 2;
    summary.batches = { count: times.length, median, p95: times[Math.ceil(times.length * 0.95) - 1] };
  }
  summary.elapsed = +((performance.now() - now) / 1000).toFixed(3);
  if (values.json) save(values.json, summary);
  console.log(JSON.stringify(summary));
}
