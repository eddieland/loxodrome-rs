// The engine can hold more than 2 GiB. Its addresses are then negative numbers in JavaScript, until somebody reads them
// without a sign. `node tests/addresses.mjs`, from the folder above. No large map: one block that nobody writes to takes
// the first 2 GiB, so that every text after it lies past them.

import "./engine.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { loadCore } from "../page/core.mjs";
import { openMap, report, Rule } from "../page/rules.mjs";

const HALF = 2 ** 31;
const { instantiate } = WebAssembly;

/** What the engine says of the small map, and the addresses that it gave. */
async function judged(past) {
  let engine;
  WebAssembly.instantiate = async (...given) => {
    const made = await instantiate(...given);
    engine = made.instance.exports;
    if (past) assert(engine.text_alloc(HALF - 8), "no room for the block");
    return made;
  };
  const core = await loadCore(readFileSync("page/engine.wasm")).finally(() => {
    WebAssembly.instantiate = instantiate;
  });
  const layout = readFileSync("page/schema.json", "utf8");
  const rule = new Rule(core, layout, readFileSync("page/swing_room.py.wasm"));
  assert.deepEqual(rule.check(), []);
  openMap(core, layout, readFileSync("example/data/playground.json", "utf8"));
  const said = report(core, [rule], "", [], { recordPasses: true });
  // A new text and a reply are where the test wants them.
  const address = engine.text_alloc(8);
  assert.equal(address < 0, past, `the engine gave ${address}`);
  return said;
}

const said = await judged(false);
assert.deepEqual([said.stopped, said.findings.length, said.gaps.length], [[], 1, 1]);
assert.deepEqual(await judged(true), said);
console.log("The engine says the same with its texts past 2 GiB");
