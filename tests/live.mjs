// The two-minute walkthrough, with an interrupted selection and a disconnected watch.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";

const { chromium } = createRequire(import.meta.url)("playwright");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
const root = mkdtempSync(join(tmpdir(), "lox_live_"));
const source = "tests/park/rules/post_clear.py";
const original = readFileSync(source, "utf8");
const changed = original.replace("mm(300)", "mm(300.3)");
function save(text) {
  writeFileSync(join(root, "saving"), text);
  renameSync(join(root, "saving"), join(root, source));
}

async function walkthrough(watch) {
  const stderr = createInterface({ input: watch.stderr });
  const [url] = await once(stderr, "line");
  assert.ok(url.startsWith("http://127.0.0.1:"));
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, colorScheme: "light" });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (req) => {
    if (!req.url().startsWith(url) || req.method() !== "GET") errors.push("unexpected request");
  });
  const ready = page.locator("body[data-state=ready]");
  const detail = ready.locator("#detail[data-status=different]");
  await page.goto(url);
  await ready.waitFor();
  assert.match(await page.innerText("#counts"), /10 examples passed/);
  save(changed);
  await detail.waitFor();
  assert.match(await page.innerText("#changes"), /2 new/);
  assert.match(await page.innerText("#key"), /East/);
  assert.match(await page.innerText("#before mark"), /mm\(300\)/);
  assert.match(await page.innerText("#after mark"), /mm\(300\.3\)/);
  assert.match(await page.innerText(".bottom"), /1659 mm[\s\S]*1500 mm[\s\S]*300\.117 mm/);
  await page.setViewportSize({ width: 700, height: 900 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.keyboard.press("ArrowDown");
  await detail.waitFor();
  assert.match(await page.innerText("#key"), /West/);
  assert.match(await page.innerText("#scene"), /East is 300\.117 mm/);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth));
  await page.keyboard.press("ArrowLeft");
  assert.match(await page.innerText("#after .caption"), /:27/);
  await page.keyboard.press("ArrowRight");
  assert.match(await page.innerText("#after .caption"), /:29/);

  // Hold the earlier selection until a broken save invalidates it.
  const held = Promise.withResolvers();
  await page.route("**/detail/*/0", held.resolve);
  await page.keyboard.press("ArrowUp");
  await page.locator("#detail[data-status=pending]").waitFor();
  const request = await held.promise;
  save(changed.replace("> 1:", "> 1"));
  await page.locator("body[data-state=error]").waitFor();
  assert.match(await page.innerText("#state"), /Old answer/);
  assert.match(await page.innerText("#error"), /Build failed[\s\S]*line 29/);
  assert.match(await page.innerText("#changes"), /2 new/);
  assert.doesNotMatch(await page.innerText("#detail"), /Checking both/);
  await request.abort();
  await page.unroute("**/detail/*/0");
  save(original);
  await detail.waitFor();
  assert.match(await page.innerText("#changes"), /2 gone/);
  assert.match(await page.innerText("#before mark"), /mm\(300\.3\)/);
  assert.match(await page.innerText("#after mark"), /mm\(300\)/);
  watch.kill("SIGINT");
  await page.locator("body[data-state=offline]").waitFor();
  assert.match(await page.innerText("#state"), /Old answer/);
  assert.deepEqual(errors, []);
}

try {
  mkdirSync(join(root, "tests/park/rules"), { recursive: true });
  for (const file of [source, "tests/park/rules/post_clear.toml", "tests/park/map.json", "tests/park/schema.toml"]) {
    copyFileSync(file, join(root, file));
  }
  const watch = spawn(resolve(".venv/bin/lox"), ["watch", source, "--page"], {
    cwd: root, env: { ...process.env, BROWSER: "/bin/true" }, stdio: ["ignore", "ignore", "pipe"],
  });
  const exited = once(watch, "exit");
  try {
    await walkthrough(watch);
  } finally {
    if (!watch.killed) watch.kill("SIGINT");
    await exited;
  }
} finally {
  await browser.close();
  rmSync(root, { recursive: true, force: true });
}
