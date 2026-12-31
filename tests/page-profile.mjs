// A page says of a rule in each language that it asks the same, and which thing is the slow one. After `make test-wasm`:
// `node tests/page-profile.mjs`, from the folder above.

import "./engine.mjs";
import { readFileSync } from "node:fs";

import { loadCore } from "../page/core.mjs";
import { profile } from "../page/profile.mjs";
import { ask, openMap, report, Rule } from "../page/rules.mjs";

const core = await loadCore(readFileSync("page/engine.wasm"));
const schema = readFileSync("target/park.json", "utf8");
const slide = [0, 1, 2, "LONG"].map((id, y) => ({
  id: `S${id}`,
  age_group: "all",
  posts: [`P${id}`],
  geometry: Array.from({ length: id === "LONG" ? 80 : 20 }, (_, x) => [x * 100, y * 5000]),
}));
const post = slide.map(({ id, geometry }) => ({ id: id.replace("S", "P"), age_group: "all", geometry: [0, geometry[0][1] + 300] }));
openMap(core, schema, JSON.stringify({ crs: "OGC:CRS84", slide, post }));

const slideKind = JSON.parse(schema).kinds.find(({ name }) => name === "slide").number;
const long = ask(core, "things", "", slideKind).find((id) => ask(core, "id_of", "", id) === "SLONG");
let elapsedNs = 0;
let projected;
const nearest = core.nearest_pin;
core.nearest_pin = (line, place) => {
  // Rebuilding the cached projection spans many clock ticks. Two warm
  // searches together take less than one tick of the coarse clock.
  elapsedNs += line === long ? (line === projected ? 40_000 : 3_000_000) : 1_250;
  projected = line;
  return nearest(line, place);
};

function measure(bytes, stepNs, options) {
  const now = performance.now;
  performance.now = () => {
    // The clock also advances while the profiler polls for its next tick.
    elapsedNs += 100;
    return Math.floor(elapsedNs / stepNs) * stepNs / 1e6;
  };
  try {
    return profile(core, schema, bytes, [], options);
  } finally {
    performance.now = now;
  }
}

const wrong = [];
const asked = new Set();
for (const end of ["py", "rs", "ts"]) {
  const expect = (what, yes) => yes || wrong.push(`${end}: ${what}`);
  const bytes = readFileSync(`target/post_near.${end}.wasm`);
  const rule = new Rule(core, schema, bytes);
  const before = JSON.stringify(report(core, [rule]));
  const said = measure(bytes, 100);
  asked.add(JSON.stringify([said.judged, said.words.find(({ word }) => word === "nearest_pin")?.calls]));
  expect("it takes some time", said.ms > 0 && said.ready_ms > 0);
  expect(`the long slide is the slowest: ${JSON.stringify(said.each.worst[0])}`, said.each.worst[0].ids[0] === "SLONG");
  const much = measure(bytes, 100, { frame_ms: 60_000 });
  expect("all fits into a minute", much.whole_map_in_a_frame && much.any_things_in_a_frame === much.judged);
  const none = measure(bytes, 100, { frame_ms: 0 });
  expect("nothing fits into no time", !none.whole_map_in_a_frame && none.any_things_in_a_frame === 0);
  // The clock of a browser can have steps of 0.1 ms.
  const coarse = measure(bytes, 100_000);
  const likely = (one, other) => one / other > 0.2 && one / other < 5;
  const texts = [said, coarse].map(({ clock_ms, each }) => JSON.stringify([clock_ms, each.us]));
  expect(`a coarse clock says about the same: ${texts.join(" ")}`, likely(coarse.each.us.half, said.each.us.half)
    && likely(coarse.each.us.worst, said.each.us.worst) && coarse.each.worst[0].ids[0] === "SLONG");
  expect("the rule says the same after it", JSON.stringify(report(core, [rule])) === before);
  rule.close();
}
if (asked.size !== 1) wrong.push(`three languages ask different things: ${[...asked].join(" ")}`);
console.log(wrong.length ? wrong.join("\n") : "a page can say where a rule spends its time, in three languages");
process.exitCode = wrong.length ? 1 : 0;
