// From the checkout root after make measures and building the small engine.
// Use a private single-language copy: in the real park most files have three readers.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { judge } from "../../page/index.mjs";

const base = "981156482ec4d1f22eb6b903d54a5921799c1fa6";
const cwd = mkdtempSync(resolve("target/decorator_"));
const park = "tests/park";
const source = `${cwd}/${park}`;
const measures = `${park}/measures/park-measures.wasm`;
const engine = readFileSync("target/wasm32-unknown-unknown/small/loxodrome_engine.wasm");
const names = execFileSync("git", ["ls-tree", "-r", "--name-only", base, park], { encoding: "utf8" }).trim().split("\n");
const files = names.filter(f => f.endsWith(".py"));
const maps = names.filter(f => f.endsWith(".json"));
assert.equal(files.length, 32);
assert.equal(maps.length, 9);
mkdirSync(`${source}/rules`, { recursive: true });
mkdirSync(`${source}/measures`);
copyFileSync(process.env.PARK_MEASURES || measures, `${cwd}/${measures}`);
for (const f of [...files, ...files.map(f => f.replace(/\.py$/, ".toml")), ...maps, ...names.filter(f => /^tests\/park\/[^/]+\.toml$/.test(f))]) {
  writeFileSync(`${cwd}/${f}`, execFileSync("git", ["show", base + ":" + f]));
}
const lox = (...args) => execFileSync(resolve(".venv/bin/lox"), args, { cwd, encoding: "utf8" });
const compile = dir => {
  lox("compile", park, "--out", dir);
  assert.equal(readdirSync(cwd + "/" + dir).filter(f => f.endsWith(".wasm")).length, files.length);
};
compile("before");
const preview = lox("upgrade", park, "--settings");
assert.equal(lox("upgrade", park, "--settings", "--write"), preview);
assert.equal(lox("upgrade", park, "--settings"), "");
assert.equal(readdirSync(source + "/rules").filter(f => f.endsWith(".toml")).length, 0);
compile("after");
const modules = files.map(f => f.split("/").pop().replace(/\.py$/, ".wasm"));
let examples = 0;
for (const name of [...modules, "schema.json"]) {
  const bytes = readFileSync(cwd + "/before/" + name);
  assert.deepEqual(readFileSync(cwd + "/after/" + name), bytes, name);
  if (process.env.BASELINE) assert.deepEqual(readFileSync(process.env.BASELINE + "/" + name), bytes, name);
  if (name.endsWith(".wasm")) {
    const [section] = WebAssembly.Module.customSections(new WebAssembly.Module(bytes), "rule");
    examples += JSON.parse(new TextDecoder().decode(section)).examples.length;
  }
}
assert.equal(examples, 154);
console.log(cwd, modules.length, "identical modules,", examples, "examples");
let browser, page;
if (process.env.CHROMIUM) {
  const { chromium } = createRequire(import.meta.url)("playwright");
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
}
try {
  if (browser) {
    page = await browser.newPage();
    await page.route("**/*", route => {
      const path = new URL(route.request().url()).pathname;
      if (path === "/") return route.fulfill({ contentType: "text/html", body: "<title>Park</title>" });
      if (/^\/(index|rules|core)\.mjs$/.test(path)) return route.fulfill({ contentType: "text/javascript", path: "page" + path });
      if (path === "/engine.wasm") return route.fulfill({ contentType: "application/wasm", body: engine });
      return route.abort();
    });
    await page.goto("http://park.test/");
  }
  const totals = { passed: 0, findings: 0, gaps: 0 };
  let cases = 0;
  for (const map of maps) {
    for (const profile of ["", "room.toml", "room-unknown.toml"]) {
      let before;
      for (const dir of ["before", "after"]) {
        const paths = [...modules.map(name => cwd + "/" + dir + "/" + name), cwd + "/" + measures];
        const layout = cwd + "/" + dir + "/schema.json";
        const flags = profile ? ["--profile", source + "/" + profile] : [];
        const args = [...flags, layout, cwd + "/" + map, ...paths];
        const native = JSON.parse(execFileSync(".venv/bin/python", ["-c",
          "import sys; from loxodrome.rules import core; print(core.judge_files(sys.argv[1:], {}, True))", ...args]));
        assert.deepEqual(native.problems, []);
        assert.deepEqual(native.stopped, []);
        assert.deepEqual(native.tried.stopped, []);
        assert.equal(Object.keys(native.builds).length, 32);
        const input = [readFileSync(layout, "utf8"), readFileSync(cwd + "/" + map, "utf8"),
          paths.map(p => readFileSync(p, page ? "base64" : undefined)), profile && readFileSync(source + "/" + profile, "utf8")];
        const web = page ? await page.evaluate(async ([layout, rows, bytes, profile]) => {
          const { judge } = await import("/index.mjs");
          return judge(layout, rows, bytes.map(b => Uint8Array.fromBase64(b)), { profile, recordPasses: true });
        }, input) : await judge(input[0], input[1], input[2], { engine, profile: input[3], recordPasses: true });
        assert.deepEqual(web, native, dir + " " + map + " " + profile);
        if (before) assert.deepEqual(native, before);
        else before = native;
      }
      for (const k of Object.keys(totals)) totals[k] += before[k].length + before.tried[k].length;
      cases++;
    }
  }
  assert.deepEqual(totals, { passed: 385, findings: 334, gaps: 580 });
  console.log(page ? "Chromium" : "Node", "and native matched", cases, "cases", totals);
} finally {
  await browser?.close();
}
