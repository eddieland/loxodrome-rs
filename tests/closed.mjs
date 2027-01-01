// The engines and the host of an ordinary build refuse a flat schema, however the feature flat-maps could get into one.
// The npm module packs page/engine.wasm. .github/scripts/wheel.py asks the wheel. `node tests/closed.mjs`, from the folder above.

import "./tools.mjs";
import "./pieces-engine.mjs";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

import { loadCore } from "../page/core.mjs";

// The refusal comes before the digest is compared, so the old one can stay.
const layout = JSON.stringify({ ...JSON.parse(readFileSync("page/schema.json", "utf8")), crs: { flat: "mower", resolution_um: 1000 } });
const refusal = /the flat frame "mower"\. Flat maps are not built yet/;
for (const engine of ["page/engine.wasm", "page/pieces.wasm"]) {
  const { call } = await loadCore(readFileSync(engine));
  const [opened, said] = JSON.parse(call("open_map", layout, 0));
  assert.ok(!opened, engine);
  assert.match(said, refusal, engine);
}
writeFileSync("target/flat-layout.json", layout);
const judge = spawnSync("target/debug/lox-judge", ["target/flat-layout.json", "example/data/playground.json"], { encoding: "utf8" });
assert.match(judge.stderr, refusal);
assert.equal(judge.status, 2);
console.log("The engines of the page and lox-judge refuse a flat schema");
