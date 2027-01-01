// A profile names what the author of a rule wrote, whatever the language, and no folder of whoever built it. Run it with
// `make test-profile`.

import "./root.mjs";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

// 60 slides of 40 positions with three posts each, and one of 9,000.
const row = (id, count, y) => ({ id, age_group: "all", posts: [0, 1, 2].map((one) => `${id}-${one}`), geometry: Array.from({ length: count }, (_, x) => [x*100,y]) });
const slides = [...Array.from({ length: 60 }, (_, at) => row(`S${at}`, 40, at * 5000)), row("LONG", 9000, -5000)];
const post = slides.flatMap(({ id, geometry, posts }) => posts.map((one, x) => ({ id: one, age_group: "all", geometry: [geometry.at(x * -1)[0], geometry[0][1]+300] })));
// The same link written twice gives two judgements of the same pair.
slides[0].posts.push(slides[0].posts[0]);
mkdirSync("target/profile", { recursive: true });
writeFileSync("target/profile/park.json", JSON.stringify({ crs: "OGC:CRS84", slide: slides, post }));

const wrong = [];
const run = (rule, map = "park") =>
  JSON.parse(execFileSync("make", ["-s", "--no-print-directory", "profile", `rule=${rule}`, `map=target/profile/${map}.json`, "json=1", "against=clean", `fast=${process.env.fast ?? ""}`], { encoding: "utf8", stdio: ["ignore", "pipe", "inherit"], maxBuffer: 1 << 26 }));
const live = Object.fromEntries(["py", "rs", "ts"].map(end => [end, run(`tests/park/rules/post_near.${end}`).rules[0]]));
// A measurement of the schema has its own share, under its name, and is no question that the rule asks again.
const heights = Array.from({ length: 200 }, (_, x) => 9000 - x * 40);
const chute = Array.from({ length: 40 }, (_, at) => ({ id: `C${at}`, into: "P", geometry: heights.map((z, x) => [x * 100,at * 5000,z]) }));
writeFileSync("target/profile/chutes.json", JSON.stringify({ crs: "OGC:CRS84", units: { pit: { depth: "mm" } }, chute, pit: [{ id: "P", geometry: {shell:[[0, 0], [100, 0], [100, 100], [0, 100]]}, depth: 400 }] }));
const drops = run("tests/park/rules/chute_drops.py", "chutes").rules[0];

// The clock of the CLI has to find the line and the functions. How large each share is depends on the
// machine, so the same modules are judged once more with one tick before each engine call and one in it.
for (const rule of ["post_near.py", "post_near.rs", "post_near.ts", "chute_drops.py"]) {
  rmSync(`target/profile/tests/park/${rule}.samples.json`, { force: true });
}
execFileSync("cargo", ["test", "-q", "--locked", "-p", "loxodrome-profile", "--lib", "sample_park_rules", "--", "--ignored"], { stdio: "inherit" });
const saved = name => JSON.parse(readFileSync(`target/profile/tests/park/${name}.json`, "utf8"));
const same = new Set();
const buildFolders = [process.cwd(), process.env.HOME, process.env.CARGO_HOME].filter(Boolean).map((folder) => resolve(folder));
for (const end of ["py", "rs", "ts"]) {
  const expect = (what, yes) => yes || wrong.push(`${end}: ${what}`);
  const name = `tests/park/rules/post_near.${end}`;
  const rule = live[end];
  const { rule: counted, flame: samples } = saved(`post_near.${end}.samples`);
  const pin = end === "ts" ? "nearestPin(" : "nearest_pin(";
  const line = readFileSync(name, "utf8").split("\n").findIndex((text) => text.includes(pin)) + 1;
  const at = (one) => one.file?.endsWith(`post_near.${end}`) && one.line === line;
  const hot = counted.lines.find(at);
  expect(`the clock finds line ${line}: ${JSON.stringify(rule.lines)}`, rule.lines.find(at)?.asks.nearest_pin > 0);
  expect(`the clock finds the function: ${JSON.stringify(rule.functions)}`, rule.functions.some((one) => /^(post_near|judge)$/.test(one.name)));
  expect(`line ${line} asks for the nearest place, and has ${hot?.share} of the samples`, hot?.share > 0.05 && hot.asks.nearest_pin > 0.05 && hot.text.includes(pin));
  expect(`the function that is judged has a name: ${JSON.stringify(counted.functions[0])}`, /^(post_near|judge)$/.test(counted.functions[0]?.name));
  // Compare counted steps, including the positions visited inside
  // nearest_pin. The first link goes towards the cost of starting.
  const visits = slides.reduce((n, row) => n + row.posts.length * row.geometry.length, 0) - slides[0].geometry.length;
  expect("counting the same guest steps", rule.steps > 0 && rule.steps === counted.steps && rule.cost.steps === counted.cost.steps);
  expect("scanning the full length of every slide", rule.cost.positions === +(visits / post.length).toPrecision(4));
  // A busy machine can delay any judgement, but hardly eight others in all three passes.
  expect(`the clock ranks the long slide: ${JSON.stringify(rule.each.worst.map((one) => one.ids))}`, rule.each.worst.filter((one) => one.ids[0] === "LONG").length === 3);
  expect("the three links of the long slide come first", counted.each.worst.every((one, at) => (one.ids[0] === "LONG") === (at < 3)));
  for (const each of [rule, counted]) expect("ten links are reported", each.each.worst.length === 10);
  for (const one of rule.each.worst) {
    const [slideId, postId] = one.ids;
    const slide = slides.find((row) => row.id === slideId);
    expect(`the link and its position counts match the map: ${JSON.stringify(one)}`,
      one.ids.length === 2 && slide?.posts.includes(postId) &&
      one.at?.length === 2 && one.at.every((value, i) => value === slide.geometry[0][i] / 1e9) &&
      one.gone_through === slide.geometry.length && one.positions === slide.geometry.length && one.things_read === 2 && one.positions_read === one.positions + 1);
  }
  const words = Object.fromEntries(rule.words.map((one) => [one.word, one.calls]));
  const links = post.length + 1;
  const places = rule.words.find((one) => one.word === "place_on");
  const repeated = rule.across.find((one) => one.word === "place_on");
  expect("each written link has a judgement", rule.judged === links && rule.each.count === links);
  expect("two of each three post places repeat locally", places?.calls === 3 * links && places.again === 2 * links);
  expect("only the first place on the repeated link counts across judgements",
    repeated?.calls === places?.calls && repeated?.repeats === 1 &&
    repeated.lines.some((one) => one.line === line && one.file?.endsWith(`post_near.${end}`) && one.repeats === 1));
  same.add(JSON.stringify([rule.things, rule.judged, rule.findings, words.nearest_pin]));
  const built = readFileSync(`target/profile/tests/park/post_near.${end}.wasm`, "latin1");
  for (const folder of buildFolders) expect(`${folder} is in the module`, !built.includes(folder));
  for (const flame of [saved(`post_near.${end}.flame`), samples]) {
    expect("the file for a viewer has as many weights as stacks, and the line", flame.profiles[0].samples.length === flame.profiles[0].weights.length && flame.shared.frames.some(at));
  }
}
if (same.size !== 1) wrong.push(`three languages were asked different things: ${[...same].join(" ")}`);

const countedDrops = saved("chute_drops.py.samples").rule;
for (const measurement of countedDrops.measurements) {
  const real = drops.measurements.find(one => one.name === measurement.name);
  if (!real || real.calls !== chute.length || real.words !== measurement.words) wrong.push(JSON.stringify(measurement));
}
if (!drops.measurements.some(({ share }) => share > 0)) wrong.push(`the clock finds no measurement: ${JSON.stringify(drops.measurements)}`);
const most = Math.max(...countedDrops.measurements.map(({ share }) => share));
if (!(most > 0.2)) wrong.push(`measurements have ${JSON.stringify(drops.measurements)}`);
for (const word of countedDrops.words) {
  const real = drops.words.find(one => one.word === word.word);
  if (!real || real.calls !== word.calls || real.again !== word.again) wrong.push(JSON.stringify(word));
}
// Advice depends on the share of the samples, just like the hot line above.
if (countedDrops.try.some(({ what }) => what === "asked again")) wrong.push(countedDrops.try[0].text);

console.log(wrong.length ? wrong.join("\n") : "a profile has the names and lines of the author, in three languages");
process.exitCode = wrong.length ? 1 : 0;
