// A page says of a rule in each language that it asks the same, and which thing is the slow one. After `make test-wasm`:
// `node tests/page-profile.mjs`, from the folder above.

import { readFileSync } from "node:fs";

import { loadCore } from "../page/core.mjs";
import { profile } from "../page/profile.mjs";
import { openMap, report, Rule } from "../page/rules.mjs";

const core = await loadCore(readFileSync("page/engine.wasm"));
const schema = readFileSync("target/park.json", "utf8");
// 20 slides of 40 positions, and one of 200,000. Each has one post.
const slide = [...Array(20).keys(), "LONG"].map((id, y) => ({
  id: `S${id}`,
  age_group: "all",
  posts: [`P${id}`],
  at: Array.from({ length: id === "LONG" ? 200_000 : 40 }, (_, x) => [x * 100, y * 5000]),
}));
const post = slide.map(({ id, at }) => ({ id: id.replace("S", "P"), age_group: "all", at: [[0, at[0][1] + 300]] }));
openMap(core, schema, JSON.stringify({ slide, post }));

const wrong = [];
const asked = new Set();
for (const end of ["py", "rs", "ts"]) {
  const expect = (what, yes) => yes || wrong.push(`${end}: ${what}`);
  const bytes = readFileSync(`target/post_near.${end}.wasm`);
  const rule = new Rule(core, schema, bytes);
  const before = JSON.stringify(report(core, [rule]));
  const said = profile(core, schema, bytes);
  asked.add(JSON.stringify([said.judged, said.words.find(({ word }) => word === "line_nearest")?.calls]));
  expect("it takes some time", said.ms > 0 && said.ready_ms > 0);
  expect(`the long slide is the slowest: ${JSON.stringify(said.each.worst[0])}`, said.each.worst[0].ids[0] === "SLONG");
  const much = profile(core, schema, bytes, [], { frame_ms: 60_000 });
  expect("all fits into a minute", much.whole_map_in_a_frame && much.any_things_in_a_frame === much.judged);
  const none = profile(core, schema, bytes, [], { frame_ms: 0 });
  expect("nothing fits into no time", !none.whole_map_in_a_frame && none.any_things_in_a_frame === 0);
  // The clock of a browser can have steps of 0.1 ms.
  const now = performance.now.bind(performance);
  performance.now = () => Math.floor(now() * 10) / 10;
  const coarse = profile(core, schema, bytes);
  performance.now = now;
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
