// A built rule says what Python says about the small map, and what its examples expect, whatever language it is written
// in. `node tests/wasm.mjs`, from the folder above.

import "./root.mjs";
import assert from "node:assert/strict";
import "./verdicts.mjs";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";

import { loadCore } from "../page/core.mjs";
import { Measures, ask, openMap, report, Rule, start } from "../page/rules.mjs";
import { CHUTES, LANGUAGES as CALLING, MEASURES, STOPS, STRIP, WHY, cutsRightSide, isRight } from "./measured.mjs";
import { compiled, python, same } from "./same.mjs";
import { walks, checkWalks } from "./walks.mjs";

const MAP = "example/data/playground.json";
const PROFILE = "example/data/busy.toml";
const LANGUAGES = ["py", "rs", "ts"];
const core = await loadCore(readFileSync("page/engine.wasm"));
const layout = readFileSync("page/schema.json", "utf8");
const wrong = [];

// The same rule in each language says the same about itself, and its examples hold.
const section = (bytes) => {
  const [said] = WebAssembly.Module.customSections(new WebAssembly.Module(bytes), "rule");
  const { rule, examples } = JSON.parse(new TextDecoder().decode(said));
  return { rule, examples };
};
function checked(schema, name, count, languages = LANGUAGES, measures = []) {
  const all = languages.map((ending) => readFileSync(`${name}.${ending}.wasm`));
  const [first, ...others] = all.map(section);
  if (first.examples.length !== count) wrong.push(`${name} has ${first.examples.length} examples`);
  if (!others.every((other) => same(first, other))) wrong.push(`${name} is another rule in another language`);
  return all.map((bytes, at) => {
    const rule = new Rule(core, schema, bytes, measures);
    wrong.push(...rule.check().map((text) => `${name}.${languages[at]}: ${text}`));
    return rule;
  });
}

const swings = checked(layout, "page/swing_room", 7);
openMap(core, layout, readFileSync(MAP, "utf8"));
for (const [i, rule] of swings.entries()) {
  const said = report(core, [rule]);
  if (said.findings.length !== 1 || said.gaps.length !== 1 || !same(said, compiled(python(MAP), `page/swing_room.${LANGUAGES[i]}.wasm`))) wrong.push(JSON.stringify(said));
}
// With a profile on top, and with a newer file beside the rule. Its examples stay as they are.
{
  const profile = readFileSync(PROFILE, "utf8");
  const file = readFileSync("example/playground/rules/swing_room.toml", "utf8");
  for (const ending of LANGUAGES) {
    const open = (more) => new Rule(core, layout, readFileSync(`page/swing_room.${ending}.wasm`), [], more);
    const rule = open({ profile });
    wrong.push(...rule.check());
    const said = report(core, [rule], profile);
    if (said.findings.length || said.tried.findings.length !== 2 || said.notes.length !== 1 || !same(said, compiled(python(MAP, PROFILE), `page/swing_room.${ending}.wasm`))) {
      wrong.push(JSON.stringify(said));
    }
    const newer = open({ file: file.replace("min_room_mm = 1200", "min_room_mm = 800") });
    wrong.push(...newer.check());
    if (report(core, [newer]).findings.length) wrong.push(`${ending}: the newer file changed nothing`);
  }
}

// A rule that its profile does not fit is not there, and the report says why.
{
  const profile = readFileSync(PROFILE, "utf8").replace("min_room_mm = 1300", "min_room_mm = 9000");
  const refused = [];
  try {
    new Rule(core, layout, readFileSync("page/swing_room.py.wasm"), [], { profile });
  } catch (why) {
    refused.push(why);
  }
  const { stopped, notes } = report(core, [], profile, refused);
  const [one] = stopped;
  if (stopped.length !== 1 || one.rule !== "swing.room" || !one.why.includes("it can be 500 to 3000") || notes.length) {
    wrong.push(`with a profile that does not fit: ${JSON.stringify({ stopped, notes })}`);
  }
}

// Links, exceptions by links, quantities of the schema, texts, whole numbers.
const park = readFileSync("target/park.json", "utf8");
// Check the same edits against ordinary release modules, without their sources.
{
  const old = mkdtempSync("target/schema-change-");
  try {
    mkdirSync(`${old}/rules`);
    mkdirSync(`${old}/measures`);
    copyFileSync(MEASURES, `${old}/measures/park-measures.wasm`);
    copyFileSync("tests/park/schema.toml", `${old}/schema.toml`);
    const schema = readFileSync(`${old}/schema.toml`, "utf8");
    for (const ending of LANGUAGES) {
      for (const name of ["net_tested", "post_near", "post_load", "post_clear", "post_pair", "post_rope", "chute_drops"]) {
        copyFileSync(`target/${name}.${ending}.wasm`, `${old}/rules/${name}.wasm`);
      }
      for (const [before, after, affected, exit = 0] of [
        ["Who it is made for.", "Who rode it.", ["net.tested", "post.load", "post.near"]],
        ["How deep the sand is", "The minimum depth", ["chute.drops"]],
        ["The chute as surveyed", "The chute as built", ["chute.drops", "post.rope"]],
        ["No rule reads it.", "Unused.", []],
        ["Post.age_group", "Post.year_group", ["post.load", "post.near"], 1],
        ["[kind.Post]", '[kind.Swing]\nis = "Frame"\nabout = "A swing."\n[kind.Post]', ["post.clear", "post.load", "post.near", "post.rope"]],
      ]) {
        writeFileSync(`${old}/new.toml`, schema.replace(before, after));
        const result = spawnSync(".venv/bin/lox", ["schema-change", old, `${old}/new.toml`, "--json"], { encoding: "utf8" });
        assert.equal(result.status, exit, result.stderr || result.stdout);
        const status = exit ? "BUILD AGAIN CANNOT HELP" : "LOOK AT IT";
        const touched = JSON.parse(result.stdout).rules.filter((r) => r.status === status);
        assert.deepEqual(touched.map((r) => r.id), affected, `${ending} ${before}`);
      }
    }
  } finally {
    rmSync(old, { recursive: true });
  }
}
checked(park, "target/net_tested", 8);
checked(park, "target/post_near", 9);
checked(park, "target/post_tether", 3);
checked(park, "target/post_room", 4);
checked(park, "target/chute_grade", 3);
checked(park, "target/post_passage", 7);
checked(park, "target/post_entries", 4);
checked(park, "target/post_load", 7);
checked(park, "target/chute_ends", 9);
checked(park, "target/chute_run", 10);
checked(park, "target/chute_band", 8);
// Three links to P give one offset. U has its own measurement.
const offsets = checked(park, "target/slide_offset", 3);
const offsetMap = openMap(core, park, readFileSync("tests/park/say-more.json", "utf8"));
for (const rule of offsets) {
  const { findings, gaps } = rule.all();
  assert.deepEqual(findings.map(f => f.key), ["slide.offset/S%23%25%2F%40@P", "slide.offset/U@P"]);
  assert.deepEqual(gaps, []);
}
core.drop_map(offsetMap);
// A distance with no local plane gives one gap, leaving the other post intact.
const farPost = openMap(core, park, JSON.stringify({
  crs: "OGC:CRS84",
  slide: [{ id: "S", geometry: [[0, 0], [1000, 0]], posts: ["P", "Q", "P"] }],
  post: [{ id: "P", geometry: [-180000000000, 0] }, { id: "Q", geometry: [0, 20000] }],
}));
for (const rule of offsets) {
  const { findings, gaps } = rule.all();
  assert.deepEqual(findings.map(f => f.key), ["slide.offset/S@Q"]);
  assert.deepEqual(gaps.map(g => [g.key, g.reason, g.about]), [["slide.offset/S@P", "too_short", "S"]]);
  rule.close();
}
core.drop_map(farPost);
checked(park, "target/chute_bare", 4);
{
  const outlines = checked(park, "target/walk_outline", 5);
  const middles = checked(park, "target/walk_middle", 4);
  const map = openMap(core, park, readFileSync(walks, "utf8"));
  for (const [i, outline] of outlines.entries()) {
    const said = report(core, [outline, middles[i]]);
    checkWalks(said);
    writeFileSync(`target/walks.${LANGUAGES[i]}.json`, JSON.stringify(said));
  }
  core.drop_map(map);
}
checked(park, "target/chute_crossings", 3);
checked(park, "target/chute_surveys", 2);
checked(park, "target/post_depth", 6);
checked(park, "target/walk_first", 5);
checked(park, "target/walk_sideways", 3);
checked(park, "target/frame_posts", 3);
checked(park, "target/permit_signed", 3);
checked(park, "target/frame_sheet", 3);
checked(park, "target/walk_pace", 5);
checked(park, "target/post_pair", 2);
// B ends within 2 m, but starts beyond the local plane for a pin.
const aprons = checked(park, "target/post_apron", 2);
const longSlide = openMap(core, park, JSON.stringify({
  crs: "OGC:CRS84",
  post: [{ id: "P", geometry: [0, 0] }],
  slide: [{ id: "A", geometry: [[0, 0], [0, 10000]] }, { id: "B", geometry: [[179672000, 0], [14000, 0]] }],
  pit: [{ id: "R", geometry: { shell: [[-5000, 0], [-6000, 0], [-5000, 2000]] } }],
}));
for (const rule of aprons) {
  const { findings, gaps } = rule.all();
  assert.deepEqual(findings.map(f => f.key), ["post.apron/P@A"]);
  assert.deepEqual(gaps.map(g => [g.key, g.reason]), [["post.apron/P@B", "too_short"]]);
  rule.close();
}
core.drop_map(longSlide);
checked(park, "target/chute_steep", 5);
checked(park, "target/chute_over", 4);
checked(park, "target/chute_spike", 9);
checked(park, "target/chute_rises", 3);
checked(park, "target/pit_size", 3);
checked(park, "target/pit_sides", 3);
// Measurements of the engine, which need no module.
checked(park, "target/chute_enters", 10);
checked(park, "target/chute_turns", 2);
checked(park, "target/chute_bend", 4);
checked(park, "target/chute_shade", 6);
const clearances = checked(park, "target/post_clear", 10);
const sloping = openMap(core, park, JSON.stringify({
  crs: "OGC:CRS84", net: [],
  post: [{ id: "P", geometry: [0, 14592] }, { id: "Q", geometry: [100000, 0] }],
  slide: [{ id: "F", geometry: [[0, 0], [10000, 4000]], posts: ["Q"] }],
}));
for (const rule of clearances) {
  const { findings, gaps } = rule.all();
  assert.deepEqual(gaps, []);
  assert.deepEqual(findings.map(f => [f.key, f.measured, f.at]), [
    ["post.clear/P", 1499, { lon_ndeg: 4974, lat_ndeg: 1989 }],
  ]);
  rule.close();
}
core.drop_map(sloping);

// Built for another schema, or read otherwise than in Python.
const refuses = (text, call) => {
  try {
    call();
  } catch ({ message }) {
    if (text instanceof RegExp ? text.test(message) : message.includes(text)) return;
    wrong.push(message);
  }
  wrong.push(`nobody says ${text}`);
};
// Rules that call measurements in a module of their own.
{
  const file = readFileSync(MEASURES);
  const [header] = WebAssembly.Module.customSections(new WebAssembly.Module(file), "measures");
  assert.equal(JSON.parse(new TextDecoder().decode(header)).format, JSON.parse(park).format);
  const measures = [new Measures(core, park, file)];
  const strips = checked(park, "target/post_strip", 9, CALLING, measures);
  const strip = openMap(core, park, readFileSync(STRIP, "utf8"));
  for (const rule of strips) {
    assert.ok(cutsRightSide(rule.all()));
    rule.close();
  }
  core.drop_map(strip);
  const drops = checked(park, "target/chute_drops", 7, CALLING, measures);
  const totals = checked(park, "target/slide_total", 4, CALLING, measures);
  const ropes = checked(park, "target/post_rope", 5, CALLING, measures);
  // Seed 61, case 26, at its original longitude. Interchange only the frame ids.
  for (const [a, b] of [["u0002", "u0001"], ["u0001", "u0002"]]) {
    const map = openMap(core, park, JSON.stringify({
      crs: "OGC:CRS84", net: [],
      post: [{ id: "u0000", geometry: [44916, 0] }],
      slide: [
        { id: a, geometry: [[0, 0], [0, 1130], [98815, 0]], posts: ["u0000"] },
        { id: b, geometry: [[89832, 0], [89832, 9044]], posts: ["u0000"] },
      ],
    }));
    for (const rule of ropes) {
      const { findings, gaps } = rule.all();
      assert.deepEqual(gaps, []);
      assert.deepEqual(findings.map(f => [f.measured, f.at]), [[18, { lon_ndeg: 89832, lat_ndeg: 9044 }]]);
    }
    core.drop_map(map);
  }
  for (const rule of ropes) rule.close();
  // What only the compiler could do otherwise than Python.
  checked(park, "target/slide_late", 2, ["py"], measures);
  openMap(core, park, readFileSync(CHUTES, "utf8"));
  for (const said of drops.map((rule) => rule.all())) if (!isRight(said)) wrong.push(JSON.stringify(said));
  openMap(core, park, JSON.stringify(STOPS));
  for (const rule of totals) refuses(WHY, () => rule.all());
  for (const ending of CALLING) {
    const bytes = readFileSync(`target/chute_drops.${ending}.wasm`);
    refuses("chute.drops calls ", () => new Rule(core, park, bytes));
    const newer = JSON.parse(park);
    newer.measures.sand.edition = "0123456789abcdef";
    refuses("another edition", () => new Rule(core, JSON.stringify(newer), bytes, measures));
    refuses("another edition", () => new Measures(core, JSON.stringify(newer), readFileSync(MEASURES)));
    // As if it was open for another edition of the schema.
    const [{ module, facts }] = measures;
    const old = { module, facts: { ...facts, measures: { ...facts.measures, sand: "0123456789abcdef" } } };
    refuses("in the edition", () => new Rule(core, park, bytes, [old]));
  }
  // What a measurement must not give. The library of each language looks.
  const lies = (rule, more) => {
    rule.start = () => {
      Rule.prototype.start.call(rule);
      const { module, facts } = rule;
      const measure = Object.fromEntries(Object.keys(facts.measures).map((name) => [name, more[name] ?? rule.parts[1].exports[name]]));
      const exports = start(core, module, facts, ask(core, "rule_texts", "", rule.number), { measure });
      Object.assign(rule, { run: exports.judge, memory: exports.memory, parts: [{ facts, exports }] });
    };
    return () => rule.all();
  };
  const said = () => core.unknown(4, 1, 0, 0);
  const listed = (...all) => all.reduce((list, one) => (core.list_add(list, one), list), core.list_new());
  const [slide, post] = ["slide", "post"].map((kind) => () => ask(core, "things", "", JSON.parse(park).kinds.find(({ name }) => name === kind).number)[0]);
  for (const [rules, name, gives, why, more] of [
    [drops, "sand", () => NaN, /did not say why/],
    // Another one said why, and gave a value all the same.
    [drops, "steepest", () => (said(), 0), /did not say why/, { sand: () => NaN }],
    [drops, "sand", () => -Infinity, /-inf/i],
    [drops, "steepest", () => -1, /did not say why/],
    [drops, "steepest", () => -3, /-3/],
    [drops, "drops", () => -2, /-2/],
    [drops, "drops", () => 1 << 30, /number of no list/],
    [totals, "total", () => Infinity, /inf/i],
    [totals, "how_many", () => 0.5, /whole number, and not 0.5/],
    [totals, "how_many", () => 2 ** 53, /whole number, and not/],
    // Number 0 is the slide.
    [totals, "closest", () => slide(), /no post/],
    [totals, "leaning", () => listed(slide()), /no post/],
    [totals, "leaning", () => listed(2 ** 32 + post()), /which means nothing/],
    [totals, "leaning", () => listed(0.5), /which means nothing/],
    [totals, "for_toddlers", () => 2, /2 for yes or no/],
    [totals, "for_toddlers", () => -2, /-2/],
    [totals, "for_toddlers", () => (said(), -1), null],
  ]) {
    openMap(core, park, rules !== totals ? readFileSync(CHUTES, "utf8") : JSON.stringify({ ...STOPS, slide: [{ ...STOPS.slide[0], posts: ["P"] }] }));
    rules.forEach((rule, at) => {
      const judge = lies(rule, { [name]: gives, ...more });
      // A module from the compiler only says that what came back means nothing.
      if (why) refuses(CALLING[at] === "rs" ? why : /\.(py|ts), line \d+: invalid measurement/, judge);
      else if (judge().gaps[0]?.reason !== "too_short") wrong.push(`${CALLING[at]}: ${name} gave a reason`);
      delete rule.start;
    });
  }
  // Any number would be a sound one in its example.
  const early = spawnSync("node", ["typescript/build.mjs", "target/park.json", "tests/park", "tests/park/rules/slide_early.ts", "target/slide_early"], { encoding: "utf8" }).stderr;
  if (!/^tests\/park\/rules\/slide_early\.ts:11:\d+: howMany measures only while the rule judges/.test(early)) wrong.push(early);
  refuses("does not say what it measures", () => new Measures(core, park, readFileSync("target/chute_drops.rs.wasm")));
}
for (const rule of swings) {
  openMap(core, park, JSON.stringify({crs:"OGC:CRS84"}));
  refuses("the open map has another schema", () => rule.all());
}
for (const ending of LANGUAGES) {
  refuses("rebuild it", () => new Rule(core, park, readFileSync(`page/swing_room.${ending}.wasm`)));
}
for (const [name, why] of [
  ["post_stops.rs", "line 11: index out of bounds: the len is 0 but the index is 0"],
  ["post_doubles.rs", "line 10: attempt to multiply with overflow"],
  // The compiler gives a number for each reason, and `lox-try` has the words.
  ["post_stops.ts", "line 12: index out of bounds"],
  ["post_doubles.ts", "line 12: whole number out of range"],
]) {
  refuses(`it stopped at P: rules/${name}, ${why}`, () => new Rule(core, park, readFileSync(`target/${name}.wasm`)).check());
}
// Each map and each example gets a new start, and each example is judged twice in one.
{
  const keeps = new Rule(core, park, readFileSync("target/post_keeps.rs.wasm"));
  openMap(core, park, JSON.stringify({ crs: "OGC:CRS84", post: [{ id: "P", geometry: [0, 0], age_group: "all" }, { id: "B 1", geometry: [0, 0] }] }));
  const said = keeps.check();
  if (said.length === 0 || said.some((text) => !text.startsWith("all"))) wrong.push(`post.keeps: ${JSON.stringify(said)}`);
  if (ask(core,"validation","").findings.length !== 1) wrong.push("the examples took the place of the open map");
  for (const time of ["first", "second"]) {
    if (keeps.all().findings.length !== 1) wrong.push(`post.keeps: another answer the ${time} time`);
  }
}
// What does not end by itself is stopped.
const fills = readFileSync("target/post_fills.ts.wasm");
wrong.push(...new Rule(core, park, fills).check());
for (const [text, group] of [["line 19: the rule ran out of steps", "toddlers"], ["line 7: the rule ran out of memory", "all"]]) {
  openMap(core, park, JSON.stringify({ crs: "OGC:CRS84", post: [{ id: "P", geometry: [0, 0], age_group: group }] }));
  const rules = [fills, readFileSync("target/post_keeps.rs.wasm")].map((bytes) => new Rule(core, park, bytes));
  refuses(text, () => rules[0].all());
  // One rule that stops does not take the answers of the other with it.
  const { stopped, findings } = report(core, rules);
  if (stopped.length !== 1 || stopped[0].rule !== "post.fills" || !stopped[0].why.includes(text) || !findings.length) {
    wrong.push(`post.fills: ${JSON.stringify({ stopped, findings })}`);
  }
}
// One that says in `budgets.toml` why it takes more is not.
wrong.push(...new Rule(core, park, readFileSync("target/post_counts.ts.wasm")).check());
const run = (program, given) => {
  throw new Error(spawnSync(`target/debug/${program}`, given, { encoding: "utf8" }).stderr);
};
refuses("reads the version of this rule", () => {
  const stale = JSON.parse(readFileSync("target/try/example/playground/swing_room.said.json", "utf8"));
  stale.rule.version = 2;
  writeFileSync("target/stale.json", JSON.stringify(stale));
  run("lox-compile", ["example/playground/rules/swing_room.py", "target/stale.json", "target/stale.wasm"]);
});
refuses("built from something else", () => {
  const given = ["target/post_load.rs.json", "tests/park/rules/post_load.toml", "target/post_near.raw.wasm", "target/stale.wasm"];
  run("lox-schema", ["finish", "tests/park/schema.toml", ...given]);
});
refuses("was built for another schema", () => {
  const given = ["target/swing_room.rs.json", "example/playground/rules/swing_room.toml", "page/swing_room.rs.wasm", "target/stale.wasm"];
  run("lox-schema", ["finish", "tests/park/schema.toml", ...given]);
});

// A module can answer anything. Then nobody may take what the rule says for the whole answer, or find it on the next map.
function answers(write) {
  const one = new Rule(core, layout, readFileSync("page/swing_room.py.wasm"));
  one.start = () => {
    one.memory = new WebAssembly.Memory({ initial: 1 });
    const view = new DataView(one.memory.buffer);
    let count = 0;
    one.run = () => write((at, value) => view.setInt32(at, value, true), (count += 1));
  };
  one.start();
  return one;
}
const passes = (put, count) => {
  put(24, -1);
  return count === 1 ? 0 : null;
};
openMap(core, layout, readFileSync(MAP, "utf8"));
for (const [text, write] of [
  ["a reason that there is not", (put, count) => passes(put, count) ?? (put(32, 99), 2)],
  ["a property that there is not", (put, count) => passes(put, count) ?? (put(36, 2), put(44, 7), 2)],
  ["a place without a name", (put, count) => passes(put, count) ?? (put(28, 64), put(64, 1), put(72, 80), put(80, 5), 0)],
  ["bounds", (put, count) => passes(put, count) ?? (put(28, 1 << 30), 0)],
  ["a rule with limits must return a reading", (put, count) => passes(put, count) ?? 3],
  ["it answered 6,", (put, count) => passes(put, count) ?? 6],
  ["the rule ran out of steps", (put, count) => passes(put, count) ?? -(3 << 24)],
]) {
  const one = answers(write);
  refuses(text, () => one.all());
  const [, { findings }] = JSON.parse(core.call("judge_said", "", one.number));
  if (findings?.length !== 0) wrong.push(`${text}: something is left`);
}

console.log(wrong.length ? wrong.join("\n") : "WebAssembly and Python agree");
process.exitCode = wrong.length ? 1 : 0;
