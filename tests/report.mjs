// Same Chromium as tests/page.mjs. A detached inspection needs neither a server
// nor access to its parent's origin, even after switching views and printing.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
const folder = mkdtempSync(join(tmpdir(), "lox-report-"));
try {
  const map = join(folder, "map.json"), out = join(folder, "report.html");
  const profile = join(folder, "profile.toml");
  writeFileSync(profile, '["swing.room"]\nversion = 1\nmin_room_mm = 1010\nwhy = "Check the half-centimetre tie"\n');
  const id = '</template></script><svg/onload=alert(1)>&"#/@%';
  const swing = [id, "__proto__", "third"].map((id, i) => ({
    id, geometry: [[179999995463, i < 2 ? 0 : 30000], [-179999995464, i < 2 ? 0 : 30000]], seats: 2, age_group: "all",
  }));
  writeFileSync(map, JSON.stringify({ crs: "OGC:CRS84", swing }));
  const result = spawnSync(".venv/bin/lox", ["report", "example/playground", "--map", map, "--profile", profile, "--out", out]);
  assert.equal(result.status, 4, result.stderr.toString());
  const file = readFileSync(out, "utf8");
  const page = await browser.newPage({ hasTouch: true, colorScheme: "light", viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(5000);
  const faults = [];
  page.on("pageerror", e => faults.push(e.message));
  page.on("console", m => { if (m.type() === "error") faults.push(m.text()); });
  page.on("request", r => faults.push(r.url()));
  page.on("dialog", async d => { faults.push(d.message()); await d.dismiss(); });
  await page.setContent('<iframe width="1300" height="800" sandbox="allow-scripts"></iframe>');
  await page.locator("iframe").evaluate((frame, source) => { frame.srcdoc = source; }, file);
  const report = page.frameLocator("iframe");
  const current = report.locator("#list [aria-current]");
  const mark = report.locator("header h1 .title-mark");
  const inks = el => [...el.querySelectorAll("path")].map(p => getComputedStyle(p).fill);
  assert.deepEqual(await mark.evaluate(inks), ["none", "rgb(238, 59, 32)", "rgb(2, 36, 61)"]);
  assert.equal((await mark.boundingBox()).width, 20);
  await report.locator("#theme").click();
  assert.deepEqual(await mark.evaluate(inks), ["rgb(247, 241, 230)", "rgb(238, 59, 32)", "rgb(2, 36, 61)"]);
  assert.equal(await report.locator("[data-set=Findings] code").innerText(), "3");
  // 505 mm is also the difference. Round the reading first so the displayed numbers add up.
  assert.deepEqual((await current.locator("td").allInnerTexts()).slice(3), ["0.51 m", "≥ 1.01 m", "0.50 m short"]);
  await report.locator("#units").click();
  assert.equal(await current.locator("td").nth(3).innerText(), "505 mm");
  await report.locator("#rule").selectOption("swing.room");
  await report.locator("[data-sort=off]").click();
  await page.keyboard.press("ArrowDown");
  const number = await current.locator("td").first().innerText();
  const subject = await current.locator("td").nth(1).innerText();
  await report.locator("#switch").click();
  assert.equal(await current.locator(".num").innerText(), number);
  assert.equal(await report.locator("#rule").inputValue(), "swing.room");
  assert.equal(await mark.count(), 1);
  await report.locator("#focus").click();
  assert.equal(await report.locator("#drawing .subject").count(), 1);
  await report.locator("#switch").click();
  assert.equal(await current.locator("td").nth(1).innerText(), subject);
  await report.locator("#switch").click();
  await report.locator("#fit").click();
  await report.locator(".marker:has(text)").click();
  await report.locator("#switch").click();
  assert.equal(await report.locator("[data-pos]").count(), 2);
  await report.locator("#where").click();
  assert.equal(await report.locator("[data-pos]").count(), 3);
  await report.locator("#query").fill("onload");
  assert.equal(await current.locator("td").nth(1).innerText(), id);
  await report.locator("#switch").click();
  assert.equal(await report.locator("#query").inputValue(), "onload");
  assert.ok((await report.locator("#detail").innerText()).includes(id));
  assert.equal(await report.locator("[onload]").count(), 0);

  // The sheet always covers the run, including results hidden by the filter.
  const body = report.locator("body");
  await body.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  assert.equal(await report.locator("#sheets .fault[data-fault]").count(), 3);
  await page.emulateMedia({ media: "print" });
  const onPaper = report.locator("#sheets h1 .title-mark");
  assert.deepEqual(await onPaper.first().evaluate(inks), ["none", "rgb(0, 0, 0)", "rgb(0, 0, 0)"]);
  await page.emulateMedia({ media: "screen" });
  await body.evaluate(() => window.dispatchEvent(new Event("afterprint")));
  assert.equal(await report.locator("#sheets article").count(), 0);
  assert.equal(await report.locator("#query").inputValue(), "onload");
  // A reader comments on these words in an opaque frame. The host policy
  // and the inspection's own hashes must both allow the list and the plan.
  const sandbox = "allow-scripts allow-popups allow-popups-to-escape-sandbox";
  const policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:";
  async function embedded(sample = false, permit = false) {
    const render = spawnSync(".venv/bin/python", ["-c", `
import sys
from pathlib import Path
from loxodrome.rules.report import page, read_snapshot
from loxodrome.rules.report.data import sample
data = read_snapshot(Path(sys.argv[1]))
limited = sys.argv[2] == "sample"
sys.stdout.buffer.write(page(sample(data, 0) if limited else data, embedded=True, pack=limited))
`, out, sample ? "sample" : "all"]);
    assert.equal(render.status, 0, render.stderr.toString());
    const source = render.stdout.toString().replace("<meta charset",
      `<meta http-equiv="Content-Security-Policy" content="${policy}"><meta charset`);
    await page.setContent(`<iframe width="1300" height="800" sandbox="${sandbox}"></iframe>`);
    await page.locator("iframe").evaluate((frame, source) => { frame.srcdoc = source; }, source);
    await report.locator("#run").click();
    assert.equal(await body.evaluate(() => window.origin), "null");
    assert.equal(await report.locator("#print, #sheets").count(), 0);
    assert.match(await report.locator("dialog[open]").innerText(), /printed sheet/);
    await report.locator("#close").click();
    if (permit) {
      await report.locator("#rule").selectOption("permit.signed");
      assert.match(await report.locator("#inspection").innerText(), /No map pin/);
      assert.equal(await current.locator("td").nth(1).innerText(), "P");
      return;
    }
    if (sample) {
      assert.match(await report.locator(".sample").innerText(), /3 findings.*omitted/);
      assert.equal(await report.locator("[data-set=Findings] code").innerText(), "3");
      assert.match(await report.locator("#list").innerText(), /sample/);
      return;
    }
    await report.locator("#query").fill("third");
    const row = await current.innerText();
    assert.equal(await current.locator("td").nth(1).innerText(), "third");
    await report.locator("#switch").click();
    await report.locator("#focus").click();
    assert.equal(await report.locator("#drawing .subject").count(), 1);
    return [row, await current.innerText(), await report.locator("#detail div.line").innerText()];
  }
  await embedded(true);
  const words = await embedded();
  writeFileSync(map, JSON.stringify({ crs: "OGC:CRS84", swing: [swing[2]] }));
  const again = spawnSync(".venv/bin/lox", ["report", "example/playground", "--map", map,
    "--profile", profile, "--out", out, "--time", "The next night"]);
  assert.equal(again.status, 4, again.stderr.toString());
  assert.deepEqual(await embedded(), words);
  // Give the Python report command just this rule, without the park's
  // deliberately broken foreign modules.
  const park = join(folder, "park");
  mkdirSync(join(park, "rules"), { recursive: true });
  copyFileSync("tests/park/schema.toml", join(park, "schema.toml"));
  copyFileSync("tests/park/rules/post_tether.toml", join(park, "rules/post_tether.toml"));
  writeFileSync(join(park, "rules/post_tether.py"),
    readFileSync("tests/park/rules/post_tether.py", "utf8").replace("tests.park.kinds", "park.kinds"));
  const tether = spawnSync(resolve(".venv/bin/lox"), ["report", "park", "--map", resolve("tests/park/tethers.json"),
    "--record-passes", "--out", out], { cwd: folder });
  assert.equal(tether.status, 4, tether.stderr.toString());
  await page.setContent('<iframe width="1300" height="800" sandbox="allow-scripts"></iframe>');
  await page.locator("iframe").evaluate((frame, source) => { frame.srcdoc = source; }, readFileSync(out, "utf8"));
  for (const [set, value] of [["Findings", "1500.253 mm"], ["Passes", "1499.696 mm"]]) {
    await report.locator(`[data-set=${set}]`).click();
    await report.locator("#rule").selectOption("post.tether");
    for (const view of ["#list", "#detail"]) {
      const seen = await report.locator(view).innerText();
      assert.ok(seen.includes(value) && seen.includes("(exact)"), seen);
      await report.locator("#switch").click();
    }
  }
  copyFileSync("tests/park/rules/permit_signed.toml", join(park, "rules/permit_signed.toml"));
  writeFileSync(join(park, "rules/permit_signed.py"),
    readFileSync("tests/park/rules/permit_signed.py", "utf8").replace("tests.park.kinds", "park.kinds"));
  const permits = spawnSync(resolve(".venv/bin/lox"), ["report", "park", "--map", resolve("tests/park/permits.json"),
    "--out", out], { cwd: folder });
  assert.equal(permits.status, 4, permits.stderr.toString());
  await page.setContent('<iframe width="1300" height="800" sandbox="allow-scripts"></iframe>');
  await page.locator("iframe").evaluate((frame, source) => { frame.srcdoc = source; }, readFileSync(out, "utf8"));
  await report.locator("#rule").selectOption("permit.signed");
  await report.locator("#severity").selectOption("error");
  await report.locator("#query").fill("permit.signed/P");
  assert.equal(await current.locator("td").nth(1).innerText(), "P");
  assert.match(await report.locator("#inspection").innerText(), /No map pin/);
  await report.locator("#switch").click();
  assert.match(await report.locator("#detail").innerText(), /No map pin/);
  assert.equal(await report.locator("#focus").isDisabled(), true);
  assert.equal(await report.locator(".marker, .pin").count(), 0);
  await report.locator("#query").fill("no matches");
  await body.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  assert.match(await report.locator("#sheets .fault[data-fault]").textContent(), /No map pin/);
  assert.doesNotMatch(await report.locator("#sheets").textContent(), /0\.000000000°/);
  await embedded(false, true);

  // The post is a witness only. The report needs no subject drawing or pin
  // from which to project this point.
  writeFileSync(join(park, "schema.toml"), `
[kind.Permit.post]
link = "Post"
about = "Where the inspector stood."
`, { flag: "a" });
  writeFileSync(join(park, "rules/permit_signed.py"), `
from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from park.kinds import Permit, Post

@rule("permit.signed", version=1, limit=AtMost("max_unsigned"))
def permit_signed(permit: Permit) -> Measured:
    """Has the inspector signed the permit?"""
    return Measured(int(not permit.signed)).show(witness=permit.post.place())

EXAMPLES = [
    Example("Unsigned", [draw(Permit, "P", signed=False, post="Q"), draw(Post, "Q", [(1, 2)])],
            fails("P", 1, witness=(1, 2))),
]
`);
  async function inspectPost(slides = []) {
    const x = 12345678900, y = -34567890123;
    writeFileSync(map, JSON.stringify({ crs: "OGC:CRS84", permit: [{ id: "P", signed: false, post: "Q" }],
      post: [{ id: "Q", geometry: [x, y] }],
      slide: slides.map(id => ({ id, geometry: [[x - 30000, y], [x - 30000, y + 18000]], posts: ["Q"] })) }));
    const witnessed = spawnSync(resolve(".venv/bin/lox"), ["report", "park", "--map", map, "--out", out], { cwd: folder });
    assert.equal(witnessed.status, 4, witnessed.stderr.toString());
    await page.setContent('<iframe width="1300" height="800" style="border:0" sandbox="allow-scripts"></iframe>');
    await page.locator("iframe").evaluate((frame, source) => { frame.srcdoc = source; }, readFileSync(out, "utf8"));
  }
  await inspectPost();
  await report.locator("#rule").selectOption("permit.signed");
  const point = "12.345678900°, -34.567890123°";
  const inspection = report.locator("#inspection");
  assert.match(await inspection.innerText(), /No map pin/);
  assert.equal(await inspection.locator(".plan .end").count(), 1);
  assert.equal(await inspection.locator(".plan .reading").textContent(), "witness");
  assert.equal(await inspection.locator(".pin").count(), 0);
  assert.equal(await inspection.locator("dt").first().innerText(), "witness");
  assert.equal(await inspection.locator("dd").first().innerText(), point);
  await report.locator("#switch").click();
  await report.locator("#query").fill("permit.signed/P");
  assert.equal(await current.count(), 1);
  assert.equal(await report.locator("#drawing .marker, #drawing .pin").count(), 0);
  assert.doesNotMatch(await report.locator("#drawing").textContent(), /No map positions/);
  const witness = report.locator("#drawing .end");
  assert.equal(await witness.count(), 1);
  assert.equal(await report.locator("#drawing.overview").count(), 1);
  await witness.click();
  assert.equal(await report.locator("#drawing.overview").count(), 0);
  assert.equal(await report.locator("#detail .line code").innerText(), "permit.signed/P");
  assert.equal(await report.locator("#drawing .reading").textContent(), "witness");
  assert.match(await report.locator("#detail").innerText(), /No map pin/);
  assert.ok((await report.locator("#detail").innerText()).includes(point));
  assert.equal(await report.locator(".marker, .pin").count(), 0);
  await report.locator("#query").fill("no matches");
  await body.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  await page.emulateMedia({ media: "print" });
  const printed = report.locator("#sheets .fault[data-fault]");
  assert.equal(await printed.locator(".plan .end").isVisible(), true);
  assert.match(await printed.innerText(), /No map pin/);
  assert.match(await printed.innerText(), /witness/);
  assert.ok((await printed.innerText()).includes(point));
  assert.equal(await printed.locator(".pin, .distance").count(), 0);
  await page.emulateMedia({ media: "screen" });
  await embedded(false, true);
  assert.equal(await inspection.locator(".plan .end").count(), 1);

  // A tether pins the post the permit shows. Move the drawn witness left
  // by an exact number of CSS pixels, independently of the map scale.
  const cdp = await page.context().newCDPSession(page);
  async function tap(x, y, diameter) {
    const radius = diameter / 2;
    await cdp.send("Input.dispatchTouchEvent", { type: "touchStart",
      touchPoints: [{ x, y, radiusX: radius, radiusY: radius }] });
    await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  }
  for (const slides of [["A"], ["A", "B"]]) {
    await inspectPost(slides);
    await report.locator("#switch").click();
    for (const top of [".marker", ".end"]) {
      async function pick({ focus = false, diameter = 0, gap = 0, offset = 0, below = 0, pin = true } = {}) {
        await report.locator("#rule").selectOption("permit.signed");
        await report.locator("#rule").selectOption("");
        if (focus) await report.locator("#focus").click();
        assert.equal(await report.locator("#drawing .marker").count(), 1);
        await witness.evaluate((dot, { gap, below }) => {
          if (below) {
            // At this shared height Chromium rounds the two bounding boxes differently.
            dot.cy.baseVal.value = 358.6;
            const marker = dot.ownerSVGElement.querySelector(".marker");
            marker.transform.baseVal.getItem(0).setTranslate(dot.cx.baseVal.value, dot.cy.baseVal.value);
          }
          dot.cx.baseVal.value -= gap;
        }, { gap, below });
        await report.locator(`#drawing ${top}`).evaluate(el => el.parentNode.append(el));
        const box = await witness.boundingBox();
        const x = box.x + box.width / 2 + offset, y = box.y + box.height / 2 + below;
        if (diameter) await tap(x, y, diameter);
        else await page.mouse.click(x, y);
        const label = JSON.stringify({ slides, top, focus, diameter, gap, offset, below });
        assert.match(await report.locator("#detail .line code").innerText(),
          pin ? /^post\.tether\// : /^permit\.signed\/P$/, label);
        assert.equal(await report.locator("#where").isVisible(), pin && slides.length > 1, label);
        if (!pin) assert.equal(await report.locator("#drawing.overview").count(), 0, label);
        if (pin && slides.length > 1) assert.equal(await report.locator("#list [data-pos]").count(), slides.length);
      }
      await pick();
      await pick({ focus: true });
      await pick({ gap: 21, offset: 4, pin: false });
      for (const diameter of [24, 36]) {
        await pick({ diameter });
        await pick({ diameter, below: 2 });
        // A quarter pixel either side of the midpoint picks the nearer mark.
        for (const offset of [-2, 4, 9, 10, 10.25]) {
          await pick({ diameter, gap: 21, offset, pin: false });
        }
        for (const offset of [10.5, 10.75, 12]) await pick({ diameter, gap: 21, offset });
        // Only centres less than a pixel apart share a spot.
        await pick({ diameter, gap: 0.75 });
        await pick({ diameter, gap: 1, pin: false });
      }
    }
  }
  await cdp.detach();

  // Walk has no drawing. The joined path survives whether its midpoint
  // supplies a pin or is shown by name alone.
  copyFileSync("tests/park/rules/walk_middle.toml", join(park, "rules/walk_middle.toml"));
  const middle = readFileSync("tests/park/rules/walk_middle.py", "utf8").replace("tests.park.kinds", "park.kinds");
  for (const pinned of [true, false]) {
    writeFileSync(join(park, "rules/walk_middle.py"), pinned ? middle :
      middle.replace(".at(_half(across))", ".show(middle=_half(across))").replaceAll("at=(", "middle=("));
    const walk = spawnSync(resolve(".venv/bin/lox"), ["report", "park", "--map", resolve("tests/park/walks.json"),
      "--out", out], { cwd: folder });
    assert.equal(walk.status, 4, walk.stderr.toString());
    await page.setContent('<iframe width="1300" height="800" sandbox="allow-scripts"></iframe>');
    await page.locator("iframe").evaluate((frame, source) => { frame.srcdoc = source; }, readFileSync(out, "utf8"));
    await report.locator("#rule").selectOption("walk.middle");
    assert.equal((await inspection.innerText()).includes("No map pin"), !pinned);
    await report.locator("#switch").click();
    await report.locator("#focus").click();
    await body.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
    for (const view of [inspection, report.locator("#drawing"), printed]) {
      assert.equal(await view.locator(".constructed .edge").count(), 1);
      assert.equal(await view.locator(".pin").count(), Number(pinned));
      assert.equal(await view.locator(".end").count(), Number(!pinned));
    }
    if (!pinned) assert.match(await printed.textContent(), /middle/);
  }
  assert.deepEqual(faults, []);
} finally {
  await browser.close();
  rmSync(folder, { recursive: true, force: true });
}
