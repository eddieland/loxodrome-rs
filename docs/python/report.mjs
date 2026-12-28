// Exercise the same offline report and controls the tutorial asks the reader to use.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  await page.setContent(readFileSync(process.argv[2], "utf8"));
  assert.equal(await page.locator("[data-set=Findings] code").innerText(), "0");
  await page.getByRole("button", { name: "Trial 2" }).click();
  await page.getByRole("button", { name: "Map", exact: true }).click();
  await page.locator("#list [data-pos]").filter({ hasText: "B tree" }).click();
  const detail = await page.locator("#detail").innerText();
  assert.ok(detail.includes("tree.load/B"), detail);
  assert.ok(detail.includes("0.000010000°, 0.000000000°"), detail);
  assert.ok(detail.includes("4 · ≤ 3"), detail);
} finally {
  await browser.close();
}
