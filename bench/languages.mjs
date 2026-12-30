// Run from bench.languages after building the ten ordinary modules.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, statSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { draw } from "./maps.mjs";

const { chromium } = createRequire(import.meta.url)("playwright");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
const map = "target/languages.json";
writeFileSync(map, JSON.stringify(draw(42, 1024).rows));
const median = (xs) => xs.toSorted((a, b) => a - b)[2];
let reference;
try {
  for (const language of ["py", "ts", "rs"]) {
    const files = process.argv.slice(2).map(name => `target/${name}.${language}.wasm`);
    const samples = [];
    for (let i = 0; i < 5; ++i) {
      const run = spawnSync("target/release/lox-judge", ["--timings", "--record-passes", "target/park.json", map, ...files],
        { encoding: "utf8", maxBuffer: 32 << 20 });
      assert.equal(run.status, 4, run.stderr);
      const timing = run.stderr.trim().split("\n").map(JSON.parse);
      const sum = (stages, key) => timing.reduce((s, r) => s + (stages.includes(r.stage) ? r[key] : 0), 0);
      const expected = JSON.parse(run.stdout);
      assert.deepEqual(expected.stopped, []);
      const { builds, ...answers } = expected;
      reference ??= answers;
      assert.deepEqual(answers, reference);

      const page = await browser.newPage();
      await page.route("**/*", route => {
        const path = new URL(route.request().url()).pathname.slice(1);
        if (!path) return route.fulfill({ contentType: "text/html", body: "<title>Park</title>" });
        if (![...files, map, "target/park.json", "page/core.mjs", "page/rules.mjs", "page/engine.wasm"].includes(path)) {
          return route.abort();
        }
        return route.fulfill({ body: readFileSync(path), contentType: path.endsWith(".mjs") ? "text/javascript" : "application/octet-stream" });
      });
      await page.goto("http://localhost/");
      const result = await page.evaluate(async ({ files, map }) => {
        const { loadCore } = await import("/page/core.mjs");
        const { Rule, openMap, report } = await import("/page/rules.mjs");
        const bytes = async path => (await fetch(path)).arrayBuffer();
        const core = await loadCore(await bytes("page/engine.wasm"));
        const schema = await (await fetch("target/park.json")).text();
        const rules = (await Promise.all(files.map(bytes))).map(b => new Rule(core, schema, b));
        for (const r of rules) if (r.check().length) throw Error(r.facts.id);
        openMap(core, schema, await (await fetch(map)).text());
        const start = performance.now();
        const said = report(core, rules, "", [], { recordPasses: true });
        const ms = performance.now() - start;
        return { said, ms, memory: rules.reduce((n, r) => n + r.memory.buffer.byteLength, 0) };
      }, { files, map });
      await page.close();
      assert.deepEqual(result.said, expected);
      samples.push([1000 * sum(["validation", "rules", "assemble"], "wall_s"), result.ms, sum(["rule"], "steps"),
        Math.max(...timing.map(r => r.peak_kib)), result.memory, files.reduce((n, f) => n + statSync(f).size, 0)]);
    }
    console.log(language, "native and page ms", samples.map(s => s.slice(0, 2)));
    console.log(language, "native ms, page ms, steps, RSS KiB, rule memory B, modules B",
      samples[0].map((_, i) => median(samples.map(s => s[i]))));
  }
  console.log("findings, gaps, passes", reference.findings.length, reference.gaps.length, reference.passed.length);
  writeFileSync("target/languages.report.json", JSON.stringify(reference));
} finally {
  await browser.close();
}
