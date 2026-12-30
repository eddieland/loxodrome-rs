// A profile names what the author of a rule wrote, whatever the language, and no folder of whoever built it. Run it with
// `make test-profile`.

import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

// 60 slides of 40 positions with three posts each, and one of 9,000.
const row = (id, count, y) => ({ id, age_group: "all", posts: [0, 1, 2].map((one) => `${id}-${one}`), geometry: Array.from({ length: count }, (_, x) => [x*100,y]) });
const slides = [...Array.from({ length: 60 }, (_, at) => row(`S${at}`, 40, at * 5000)), row("LONG", 9000, -5000)];
const post = slides.flatMap(({ id, geometry, posts }) => posts.map((one, x) => ({ id: one, age_group: "all", geometry: [geometry.at(x * -1)[0], geometry[0][1]+300] })));
mkdirSync("target/profile", { recursive: true });
writeFileSync("target/profile/park.json", JSON.stringify({ crs: "OGC:CRS84", slide: slides, post }));

const wrong = [];
const run = (rule, map = "park") =>
  JSON.parse(execFileSync("make", ["-s", "profile", `rule=${rule}`, `map=target/profile/${map}.json`, "json=1", "against=clean", `fast=${process.env.fast ?? ""}`], { encoding: "utf8", stdio: ["ignore", "pipe", "inherit"], maxBuffer: 1 << 26 }));
const same = new Set();
const buildFolders = [process.cwd(), process.env.HOME, process.env.CARGO_HOME].filter(Boolean).map((folder) => resolve(folder));
for (const end of ["py", "rs", "ts"]) {
  const expect = (what, yes) => yes || wrong.push(`${end}: ${what}`);
  const name = `tests/park/rules/post_near.${end}`;
  const rule = run(name).rules[0];
  const line = readFileSync(name, "utf8").split("\n").findIndex((text) => text.includes("nearest(")) + 1;
  const hot = rule.lines.find((one) => one.file.endsWith(`post_near.${end}`) && one.line === line);
  expect(`line ${line} asks for the nearest place, and has ${hot?.share} of the time`, hot?.share > 0.05 && hot.asks.line_nearest > 0.05 && hot.text.includes("nearest("));
  expect(`the function that is judged has a name: ${JSON.stringify(rule.functions[0])}`, /^(post_near|judge)$/.test(rule.functions[0]?.name));
  expect("the long slide is the slowest", rule.each.worst.slice(0, 3).every((one) => one.ids[0] === "LONG" && one.at.length === 2));
  const words = Object.fromEntries(rule.words.map((one) => [one.word, one.calls]));
  same.add(JSON.stringify([rule.things, rule.judged, rule.findings, words.line_nearest]));
  const built = readFileSync(`target/profile/tests/park/post_near.${end}.wasm`, "latin1");
  for (const folder of buildFolders) expect(`${folder} is in the module`, !built.includes(folder));
  const flame = JSON.parse(readFileSync(`target/profile/tests/park/post_near.${end}.flame.json`, "utf8"));
  expect("the file for a viewer has as many weights as stacks", flame.profiles[0].samples.length === flame.profiles[0].weights.length && flame.shared.frames.some((one) => one.line === line));
}
if (same.size !== 1) wrong.push(`three languages were asked different things: ${[...same].join(" ")}`);

// A measurement of the schema has its own share, under its name, and is no question that the rule asks again.
const heights = Array.from({ length: 200 }, (_, x) => 9000 - x * 40);
const chute = Array.from({ length: 40 }, (_, at) => ({ id: `C${at}`, into: "P", geometry: heights.map((z, x) => [x * 100,at * 5000,z]) }));
writeFileSync("target/profile/chutes.json", JSON.stringify({ crs: "OGC:CRS84", units: { pit: { depth: "mm" } }, chute, pit: [{ id: "P", geometry: {shell:[[0, 0], [100, 0], [100, 100], [0, 100]]}, depth: 400 }] }));
const drops = run("tests/park/rules/chute_drops.py", "chutes").rules[0];
const most = Math.max(...drops.measurements.map(({ share }) => share));
if (!(most > 0.2)) wrong.push(`measurements have ${JSON.stringify(drops.measurements)}`);
if (drops.try.some(({ what }) => what === "asked again")) wrong.push(drops.try[0].text);

// New handles on every judgement. The first walk is the only one nobody
// has yet seen when it measures itself. Avoid assertions on sampled time.
const width = "bench/width/rules/odd_width.py";
const walk = Array.from({ length: 400 }, (_, i) => ({
  id: String(i), left: ["l" + i], right: ["r" + i],
  beside: [i - 2, i - 1, i + 1, i + 2].filter(j => j >= 0 && j < 400).map(String),
}));
const bank = walk.flatMap(({ left, right }, i) => [...left, ...right].map((id, side) => {
  const y = i * 50000 + side * 12000;
  return { id, geometry: [[0, y], [6000, y]] };
}));
writeFileSync("target/profile/walks.json", JSON.stringify({ crs: "OGC:CRS84", bank, walk }));
const widths = run(width, "walks").rules[0];
const lines = readFileSync(width, "utf8").split("\n");
for (const word of ["along_open", "along_stat"]) {
  const one = widths.across.find(item => item.word === word);
  const repeats = text => one?.lines.find(at => at.file.endsWith(width) && lines[at.line - 1].includes(text))?.repeats;
  if (one?.calls !== 1994 || one.repeats !== 1594 || repeats("walk.right") !== 399 || repeats("other.right") !== 1195) {
    wrong.push(`lost the two sources of repeated widths for ${word}: ${JSON.stringify(one)}`);
  }
}

console.log(wrong.length ? wrong.join("\n") : "a profile has the names and lines of the author, in three languages");
process.exitCode = wrong.length ? 1 : 0;
