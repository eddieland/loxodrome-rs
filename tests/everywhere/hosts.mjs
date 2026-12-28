// A case compares the same bytes, layout, rows and settings in both hosts.
// Group by module and profile so neither host recompiles for each map.
import { execFile } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { availableParallelism } from "node:os";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { chromium } from "./chromium.mjs";

const run = promisify(execFile);

export async function hosts(layout, jobs) {
  if (!jobs.length) return [];
  const schema = JSON.stringify(layout);
  const pending = new Map();
  for (const [i, { base, lang, park, profile = "" }] of jobs.entries()) {
    const path = `${base}.${lang}.wasm`;
    if (!pending.has(path)) pending.set(path, []);
    pending.get(path).push({ i, park: JSON.stringify(park), profile });
  }
  const groups = Array.from(pending, ([path, cases]) => ({
    path, check: jobs[cases[0].i].check ?? false, cases: cases.sort((a, b) => a.profile.localeCompare(b.profile)),
  }));
  const dir = mkdtempSync(resolve("target/everywhere-"));
  const results = jobs.map(() => ({}));
  async function collect(key, host) {
    try {
      const batch = await host();
      if (batch.length !== jobs.length) throw new Error(`expected ${jobs.length} replies, got ${batch.length}`);
      let j = 0;
      for (const { cases } of groups) {
        for (const { i } of cases) results[i][key] = batch[j++];
      }
    } catch (error) {
      for (const result of results) result[key] = { error: error.message };
    }
  }
  try {
    const profile = dir + "/chrome";
    mkdirSync(profile);
    await Promise.all([
      collect("browser", () => chromium(profile, schema, groups)),
      collect("native", () => native(dir, schema, groups)),
    ]);
    return results;
  } finally {
    rmSync(dir, { recursive: true, force: true, maxRetries: 3 });
  }
}

let binary;
async function native(dir, schema, groups) {
  // Ask cargo for the test executable to avoid scraping test harness output.
  if (!binary) {
    const { stdout } = await run("cargo", [
      "test", "--locked", "-q", "-p", "loxodrome-host", "--lib", "--no-run", "--message-format=json",
    ], { maxBuffer: 16 * 1024 * 1024 });
    binary = stdout.trim().split("\n").map(line => JSON.parse(line)).find(item => item.executable).executable;
  }
  // Split only between modules. Each worker owns its maps and guest memory,
  // and the replies are read back in the original order.
  const width = Math.ceil(groups.length / Math.min(3, availableParallelism()));
  const workers = [];
  for (let i = 0; i < groups.length; i += width) {
    workers.push(worker(dir + "/native-" + i, schema, groups.slice(i, i + width)));
  }
  return (await Promise.all(workers)).flat();
}

async function worker(dir, schema, groups) {
  try {
    mkdirSync(dir);
    writeFileSync(dir + "/in.json", JSON.stringify({ schema, groups }));
    await run(binary, ["--ignored", "--exact", "everywhere::parks"], {
      env: { ...process.env, LOX_TEST_BATCH: dir }, timeout: 120_000,
    });
    const results = JSON.parse(readFileSync(dir + "/out.json", "utf8"));
    if (results.length !== groups.reduce((n, group) => n + group.cases.length, 0)) {
      throw new Error("Incomplete native batch");
    }
    return results;
  } catch (error) {
    const reason = error.killed ? "native worker timeout" : error.message + (error.stdout ?? "");
    return groups.flatMap(group => group.cases.map(() => ({ error: reason })));
  }
}
