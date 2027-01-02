// Outside of a browser, a rule in each language says what Python says. `node tests/native.mjs`, from the folder above.

import "./root.mjs";
import assert from "node:assert/strict";
import { judge as pageJudge } from "../page/index.mjs";
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

import { CHUTES, LANGUAGES as CALLING, MEASURES, STOPS, STRIP, WHY, cutsRightSide, isRight } from "./measured.mjs";
import { compiled, nativeReport, python, same } from "./same.mjs";
import { walks } from "./walks.mjs";

const MAP = "example/data/playground.json";
const PROFILE = "example/data/busy.toml";
const LANGUAGES = ["py", "rs", "ts"];
const PARK = [
  "walk_first", "walk_sideways",
  "net_tested", "post_near", "post_load", "chute_ends", "chute_steep", "pit_size", "chute_enters", "chute_turns",
  "chute_bend", "chute_shade", "post_clear", "post_passage", "post_room", "chute_grade", "pit_sides",
];
const judge = (...given) => nativeReport(given, { encoding: "utf8" });
const wrong = [];

const wanted = python(MAP);
if (wanted.findings.length !== 1 || wanted.gaps.length !== 1) wrong.push("the small map is another one");
for (const ending of LANGUAGES) {
  const said = JSON.parse(judge("page/schema.json", MAP, `page/swing_room.${ending}.wasm`));
  if (!same(said, compiled(wanted, `page/swing_room.${ending}.wasm`))) wrong.push(`${ending}: ${JSON.stringify(said)}`);
  const tried = JSON.parse(judge("--profile", PROFILE, "page/schema.json", MAP, `page/swing_room.${ending}.wasm`));
  if (!same(tried, compiled(python(MAP, PROFILE), `page/swing_room.${ending}.wasm`))) wrong.push(`${ending}, with a profile: ${JSON.stringify(tried)}`);
  const paths = JSON.parse(judge("target/park.json", walks, `target/walk_outline.${ending}.wasm`, `target/walk_middle.${ending}.wasm`));
  if (!same(paths, JSON.parse(readFileSync(`target/walks.${ending}.json`, "utf8")))) wrong.push(`walks.${ending}: ${JSON.stringify(paths)}`);
  // It checks the examples of each rule first.
  judge("target/park.json", "tests/park/empty.json", ...PARK.map((name) => `target/${name}.${ending}.wasm`));
}
// A five-meter window can start between drawn places. Compare the full
// reports, including gaps, pins and the end of the window.
const windows = "target/windows.json";
writeFileSync(windows, JSON.stringify({ crs: "OGC:CRS84", chute: [
  { id: "bend", geometry: [[0, 0, 800], [30000, 0, 800], [60000, 0, 0], [90000, 0, 0]] },
  { id: "short", geometry: [[0, 0, 800], [20000, 0, 0]] },
  { id: "unknown", geometry: [[0, 0, null], [60000, 0, 0]] },
] }));
let first;
for (const language of LANGUAGES) {
  const file = `target/chute_over.${language}.wasm`;
  const native = JSON.parse(judge("target/park.json", windows, file));
  const page = await pageJudge(readFileSync("target/park.json", "utf8"), readFileSync(windows, "utf8"), [readFileSync(file)]);
  first ??= native;
  assert.equal(native.findings[0].measured, 800);
  assert.equal(native.gaps.length, 2);
  assert.deepEqual(native, compiled(first, file));
  assert.deepEqual(page, native);
}
// Rows that no rule can see are said too, and ids come in the order of their letters.
const odd = ["A\"", "A!", "A", "AZ", "A\\"].map((id) => ({ id, geometry: [[0, 0], [10000, 0]], seats: 9, age_group: "all" }));
const rows = { crs: "OGC:CRS84", swing: [...odd, { id: "B 1", geometry: [[0, 0], [10000, 0]] }, { id: "C", geometry: [0, 0] }] };
writeFileSync("target/odd.json", JSON.stringify(rows));
const report = [JSON.parse(judge("page/schema.json", "target/odd.json", "page/swing_room.rs.wasm")), compiled(python("target/odd.json"), "page/swing_room.rs.wasm")];
const [{ problems, findings }] = report;
if (!same(...report) || problems.length !== 0 || findings.length !== 7) wrong.push(JSON.stringify(report));
const stops = (map, name, why, id = "P") => {
  const { status, stdout } = spawnSync("target/debug/lox-judge", ["target/park.json", map, `target/${name}.wasm`], { encoding: "utf8" });
  const report = JSON.parse(stdout);
  if (!same(report, compiled(report, `target/${name}.wasm`))) wrong.push(`${name}: missing or wrong build`);
  const message = report.stopped[0].why;
  if (status !== 1 || !message.includes(`it stopped at ${id}: ${why}`)) wrong.push(`${name}: ${message}`);
  return message;
};
for (const [name, why] of [
  ["post_stops.rs", "rules/post_stops.rs, line 11: index out of bounds: the len is 0 but the index is 0"],
  ["post_stops.ts", "rules/post_stops.ts, line 12: index out of bounds"],
  ["post_doubles.rs", "rules/post_doubles.rs, line 10: attempt to multiply with overflow"],
  ["post_doubles.ts", "rules/post_doubles.ts, line 12: whole number out of range"],
]) {
  stops("tests/park/empty.json", name, why);
}
for (const lang of LANGUAGES) {
  const offsets = JSON.parse(judge("target/park.json", "tests/park/say-more.json", `target/slide_offset.${lang}.wasm`));
  const keys = offsets.findings.map(f => f.key);
  if (!same(keys, ["slide.offset/S%23%25%2F%40@P", "slide.offset/U@P"])) wrong.push(JSON.stringify(offsets));
}
// Its own limits come before those of the host, which know no line.
for (const [group, why] of [
  ["toddlers", "rules/post_fills.ts, line 19: the rule ran out of steps"], ["all", "rules/post_fills.ts, line 7: the rule ran out of memory"],
]) {
  writeFileSync("target/fills.json", JSON.stringify({ crs: "OGC:CRS84", post: [{ id: "P", geometry: [0, 0], age_group: group }] }));
  const said = stops("target/fills.json", "post_fills.ts", why);
  if (!said.includes('["post.fills"] with times = 10')) wrong.push(said);
}
// A kept 0.1.1 run includes the entire stop, including its budget advice.
// Use the park module without the extra allowance in budgets.toml.
const slow = stops("tests/park/three.json", "post_counts.ts", "it takes more than", "Q");
const previous = [
  "post.counts: it stopped at Q: it takes more than 100000000 steps for each thing, on average:",
  "5200000000 steps in 2 calls, on a map with 2 things. Check for repeated work.",
  "With reachable, each start searches afresh. Use fewer starts if the rule allows,",
  "or compute component sizes once for a complete two-way network.",
  "It used 1299999874 steps for this thing and 1 MB of memory.",
  "If it has a reason to take so much, ask for more in budgets.toml beside the schema,",
  'where a reviewer sees it: ["post.counts"] with times = 10 and why = "…". Then build it again',
].join(" ");
if (slow !== previous) wrong.push(`post.counts changed its stop: ${slow}`);

// Rules that call measurements in a module of their own.
const tell = (...given) => spawnSync("target/debug/lox-judge", given, { encoding: "utf8" });
writeFileSync("target/stops.json", JSON.stringify(STOPS));
const asked = [];
for (const ending of CALLING) {
  const strip = JSON.parse(judge("target/park.json", STRIP, `target/post_strip.${ending}.wasm`, MEASURES));
  if (!cutsRightSide(strip)) wrong.push(`${ending}: ${JSON.stringify(strip)}`);
  const [drops, total] = ["chute_drops", "slide_total"].map((name) => `target/${name}.${ending}.wasm`);
  const said = JSON.parse(judge("target/park.json", CHUTES, drops, total, MEASURES));
  if (!isRight(said)) wrong.push(`${ending}: ${JSON.stringify(said)}`);
  if (!same(said.missing_tables, { slide: ["slide.total"] })) wrong.push(JSON.stringify(said));
  // Counting changes nothing, and gives the same count for each language.
  const uncounted = JSON.parse(judge("target/park.json", CHUTES, MEASURES, drops));
  const counted = tell("--cost", "target/park.json", CHUTES, MEASURES, drops);
  if (!same(JSON.parse(counted.stdout), uncounted)) wrong.push(counted.stdout);
  const costs = [...counted.stderr.matchAll(/asks (\w+): (\d+) calls, (\d+ words, \d+ steps)/g)].map(([, ...one]) => one);
  asked.push(costs);
  if (!same(costs.map(([name, calls]) => [name, calls]), [["drops", "3"], ["sand", "3"], ["steepest", "5"]])) wrong.push(counted.stderr);
  const alone = tell("target/park.json", CHUTES, drops);
  if (alone.status !== 1 || !JSON.parse(alone.stdout).stopped[0].why.includes("nobody handed over the module")) wrong.push(alone.stdout);
  const stopped = tell("target/park.json", "target/stops.json", total, MEASURES);
  if (stopped.status !== 1 || !WHY.test(JSON.parse(stopped.stdout).stopped[0].why)) wrong.push(`${ending}: ${stopped.stdout}`);
}
if (!asked.every((one) => same(one, asked[0]))) wrong.push(JSON.stringify(asked));
console.log(wrong.length ? wrong.join("\n") : "the native host and Python agree");
process.exitCode = wrong.length ? 1 : 0;
