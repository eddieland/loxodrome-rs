// The page says what Python says, before and after a drag. `node tests/page.mjs`, from the folder above; needs Playwright.

import "./root.mjs";
import { readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { extname, join, normalize } from "node:path";

import { compiled, python, same } from "./same.mjs";

const { chromium } = createRequire(import.meta.url)("playwright");
const types = { ".mjs": "text/javascript", ".html": "text/html", ".wasm": "application/wasm" };
const server = createServer((request, response) => {
  try {
    const file = join(".", normalize(request.url));
    response.writeHead(200, { "content-type": types[extname(file)] ?? "text/plain" }).end(readFileSync(file));
  } catch {
    response.writeHead(404).end();
  }
});
await new Promise((ready) => server.listen(0, "127.0.0.1", ready));

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
const page = await browser.newPage();
const wrong = [];
page.on("pageerror", (error) => wrong.push(error.message));
await page.goto(`http://127.0.0.1:${server.address().port}/page/index.html`);
await page.waitForSelector("circle", { timeout: 10_000 }).catch(() => {});
const said = async () => {
  const { rules, ...said } = JSON.parse(await page.evaluate(() => document.body.dataset.said ?? "null"));
  if (rules[0].state !== "up to date") wrong.push(JSON.stringify(rules));
  return said;
};

const languages = await page.locator("option").allTextContents();
/** What the rule in each language says about the map as it is now. */
async function agree(file) {
  const all = python(file);
  for (const language of languages) {
    await page.selectOption("select", language);
    const one = await said();
    const ending = { Python: "py", TypeScript: "ts", Rust: "rs" }[language];
    if (!same(one, compiled(all, `page/swing_room.${ending}.wasm`))) wrong.push(`${language} says ${JSON.stringify(one)}`);
  }
  return all;
}

const first = await agree("example/data/playground.json");

// A delayed redraw replaces every circle. Find and measure the current end in one browser task.
function endOfBeam(id) {
  return page.evaluate(id => {
    const ends = document.querySelectorAll(`circle[data-id="${id}"]`);
    if (ends.length !== 1) throw new Error(`${id} has ${ends.length} handles`);
    const [circle] = ends;
    const box = circle.ownerSVGElement.getBoundingClientRect();
    const end = circle.getBoundingClientRect();
    const visible = end.left >= box.left && end.right <= box.right && end.top >= box.top && end.bottom <= box.bottom;
    return { x: end.x, y: end.y, visible };
  }, id);
}

async function shorten(id) {
  const { x, y } = await endOfBeam(id);
  await page.mouse.move(x + 6, y + 6);
  await page.mouse.down();
  await page.mouse.move(x - 24, y + 6);
  await page.mouse.up();
  return x - 24 - (await page.locator("svg").boundingBox()).x;
}

// Shorten the first beam by about 30 pixels, and judge the same map in Python.
const end = await shorten("by-the-oak");
const rows = JSON.parse(readFileSync("example/data/playground.json", "utf8"));
rows.swing[0].geometry[1][0] = rows.swing[0].geometry[0][0] + Math.round((end - 40) * 100);
writeFileSync("target/dragged.json", JSON.stringify(rows));
const second = await agree("target/dragged.json");
if (second.findings.length !== first.findings.length + 1) wrong.push("the drag changed nothing");

// The supplied map has two more beams below the first two. Every end must be reachable.
for (const { id } of rows.swing) {
  const handle = page.locator(`circle[data-id="${id}"]`);
  const { visible } = await endOfBeam(id);
  if (!visible) {
    wrong.push(`${id} is clipped`);
    continue;
  }
  const to = await shorten(id);
  if (Math.abs(to - Number(await handle.getAttribute("cx"))) > 1) wrong.push(`${id} could not be dragged`);
}

// A rule that stops has no verdict on anything, and nothing may look as if it passed.
await page.route("**/rules.mjs", async (route) => {
  const text = readFileSync("page/rules.mjs", "utf8");
  await route.fulfill({ contentType: "text/javascript", body: text.replace("const said = rule.all(options);", 'throw new Error("it stopped");') });
});
await page.reload();
await page.waitForSelector("circle", { timeout: 10_000 }).catch(() => {});
const drawn = await page.locator("svg text").allTextContents();
if (!drawn.length || !drawn.every((text) => text.endsWith(": it stopped"))) wrong.push(`with a rule that stopped: ${JSON.stringify(drawn)}`);

await page.unroute("**/rules.mjs");

// Keep the original JSON until the engine has checked every name.
async function demo(body) {
  await page.route("**/playground.json", (route) => route.fulfill({ contentType: "application/json", body }));
  await page.reload();
  await page.waitForFunction(() => document.body.dataset.said, null, { timeout: 5000 }).catch(() => {});
  await page.unroute("**/playground.json");
  return JSON.parse(await page.evaluate(() => document.body.dataset.said ?? "null"));
}
const [good, bad, small] = JSON.parse(readFileSync("example/data/playground.json", "utf8")).swing;
const swings = (...swing) => JSON.stringify({ crs: "OGC:CRS84", swing });
// Only the complete beam passes. Drag the last vertex back towards the bend.
for (const language of languages) {
  await demo(swings({ ...good, geometry: [[0, 0], [5000, 0], [5000, 22000]] }));
  await page.selectOption("select", language);
  const lines = await page.locator("line.passes").evaluateAll(all => all.map(line =>
    ["x1", "y1", "x2", "y2"].map(name => Number(line.getAttribute(name)))));
  const [first, last] = lines;
  if (lines.length !== 2 || first[2] !== last[0] || first[3] !== last[1] || last[1] === last[3]) {
    wrong.push(`${language} drew only part of the passing beam: ${JSON.stringify(lines)}`);
    continue;
  }
  const svg = await page.locator("svg").boundingBox();
  await page.mouse.move(svg.x + last[2], svg.y + last[3]);
  await page.mouse.down();
  await page.mouse.move(svg.x + last[0], svg.y + (last[1] + last[3]) / 2);
  await page.mouse.up();
  if (await page.locator("line.fails").count() !== 2 || (await said()).findings.length !== 1) {
    wrong.push(`${language} did not rejudge the whole beam after dragging its end`);
  }
}

const refused = await demo(swings(good).replace('"seats":2', '"seats":3,"seats":2'));
if (!refused?.problems[0]?.fatal || !/seats.*once/.test(await page.locator("body").innerText()) || await page.locator("svg line").count()) {
  wrong.push("a repeated field should refuse the map before drawing");
}

await demo(swings({ ...bad, id: "S/1" }, { ...good, id: "S%2F1" }, { ...small, seats: 0 }));
const labels = await page.locator("svg text").allTextContents();
if (!labels.some(text => text.startsWith("S/1: 812")) || !same(labels.filter(text => text.endsWith(": passes")), ["S%2F1: passes"])
    || await page.locator("line.passes").count() !== 1 || await page.locator("line.fails").count() !== 1) {
  wrong.push(`only a passing comparison can pass: ${JSON.stringify(labels)}`);
}

for (const row of [{ ...good, id: undefined }, { ...good, geometry: undefined }, { ...good, geometry: [good.geometry[0]] }]) {
  const report = await demo(swings(row, small));
  const body = await page.locator("body").innerText();
  const detail = report?.findings.find(f => f.row === 1)?.detail;
  if (!detail || !body.includes(detail) || body.includes("undefined:") || !body.includes("small-one: passes") || await page.locator("line.passes").count() !== 1) {
    wrong.push(`missing row diagnosis or wrong verdict: ${body}`);
    continue;
  }
  await shorten("small-one");
  if (!(await page.locator("body").innerText()).includes(detail) || await page.locator("line.fails").count() !== 1 || await page.locator("line.passes").count()) {
    wrong.push("dragging the other swing lost a diagnosis or kept a stale pass");
  }
}
if (!await demo(swings()) || await page.locator("svg line").count()) wrong.push("an empty table should draw no swings");

// The page for a folder of anybody's own says what Python says, and draws every thing.
await page.goto(`http://127.0.0.1:${server.address().port}/target/show/example/playground/index.html`);
await page.waitForSelector("svg path", { timeout: 10_000 }).catch(() => {});
const shown = JSON.parse(await page.evaluate(() => document.body.dataset.said ?? "null"));
const label = await page.locator("small").allTextContents();
if (!label.some(text => text.includes(shown.builds["swing.room"].module))) wrong.push("missing build on the report");
const things = Object.values(JSON.parse(readFileSync("example/data/playground.json", "utf8"))).flat().filter(({ geometry }) => geometry?.length).length;
const drawnThere = await page.locator("svg path").evaluateAll((all) => all.map((one) => one.getAttribute("d").split("M").length - 1));
if (!same(shown?.findings, first.findings) || !same(shown?.gaps, first.gaps)) wrong.push(`the page of a folder says ${JSON.stringify(shown)}`);
// One line that leads east is still a drawing with some height.
await page.route("**/map.json", (route) => route.fulfill({ json: { crs: "OGC:CRS84", swing: [{ id: "A", geometry: [[139000000000.0, 35000000000.0], [139000100000.0, 35000000000.0]] }] } }));
await page.reload();
await page.waitForSelector("svg path", { timeout: 10_000 }).catch(() => {});
const [, , wide, high] = ((await page.getAttribute("svg", "viewBox")) ?? "0 0 0 0").split(" ").map(Number);
if (!(high > wide / 200)) wrong.push(`one line that leads east is drawn in a box of ${wide} by ${high}`);
if (drawnThere.reduce((sum, one) => sum + one, 0) !== things) wrong.push(`it draws ${drawnThere} of ${things} things`);

await page.unroute("**/map.json");
await page.route("**/map.json", (route) => route.fulfill({ json: {
  crs: "OGC:CRS84", units: { swing: { seats: "widgets" } },
  swing: [{ id: "A", geometry: [[139e9, 35e9], [139.0001e9, 35e9]], seats: 2 }],
} }));
await page.reload();
await page.waitForFunction(() => document.body.dataset.said);
const withBadUnit = JSON.parse(await page.evaluate(() => document.body.dataset.said));
if (withBadUnit.findings[0]?.rule !== "schema.invalid_unit" || await page.locator("svg path").count() !== 1) {
  wrong.push(`a bad unit should leave its row visible: ${JSON.stringify(withBadUnit)}`);
}

await page.unroute("**/map.json");
for (const data of [{ crs: "OGC:CRS84" }, { crs: "OGC:CRS84", swing: [] }]) {
  await page.route("**/map.json", (route) => route.fulfill({ json: data }));
  await page.reload();
  await page.waitForFunction(() => document.body.dataset.said);
  const notices = await page.locator("li").filter({ hasText: "swing table is absent" }).allTextContents();
  if (data.swing ? notices.length : notices.length !== 1 || !notices[0].includes("swing.room")) {
    wrong.push(`unexpected notices on ${JSON.stringify(data)}: ${JSON.stringify(notices)}`);
  }
  await page.unroute("**/map.json");
}

await browser.close();
server.close();
console.log(wrong.length ? wrong.join("\n") : `${languages.join(", ")}: the page and Python agree: ${second.findings.map(({ key, measured }) => `${key} ${measured} mm`).join(", ")}`);
process.exitCode = wrong.length ? 1 : 0;
