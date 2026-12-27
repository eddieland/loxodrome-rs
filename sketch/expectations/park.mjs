// From the repository root, run with no arguments to build and test.
// Give a schema.toml and a directory of the resulting .wasm files to check them.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../../page/core.mjs";
import { Rule, openMap } from "../../page/rules.mjs";
import { open, pack } from "./fit.mjs";

const work = "target/expectations";
const modules = work + "/rules";
const park = "tests/park/schema.toml";
const names = ["frame_support", "post_near", "post_load"];
const layout = path => JSON.parse(execFileSync("target/debug/lox-schema", ["layout", path]));
const run = (cmd, ...args) => execFileSync(cmd, args, { stdio: "inherit" });

function build() {
  mkdirSync(modules, { recursive: true });
  cpSync("sketch/expectations/rules", work + "/park/rules", { recursive: true });
  cpSync(park, work + "/park/schema.toml");
  run("make", "-s", "page/engine.wasm");
  run("make", "-s", "foreign", "rule=tests/park/rules/post_load.rs", "trying=" + work);
  run("make", "-s", "foreign", "rule=tests/park/rules/post_near.ts", "trying=" + work);
  run("uv", "run", "--locked", "lox", "compile", work + "/park/rules/frame_support.py", "--out", work + "/frame_support.wasm");
}

function check(core, file, folder) {
  const schema = layout(file);
  const files = readdirSync(folder).filter(f => f.endsWith(".wasm")).sort();
  assert(files.length, "No modules in " + folder);
  for (const name of files) {
    try {
      const { rule, notes } = open(core, schema, readFileSync(folder + "/" + name));
      rule.close();
      console.log(name, notes.length ? "look at it — " + notes.join(" ") : "fits — expectations and examples agree.");
    } catch (e) {
      console.log(name, "build again —", e.message);
      process.exitCode = 1;
    }
  }
}

function demonstrate(core) {
  const original = layout(park);
  const source = readFileSync(park, "utf8");
  const edit = (name, toml) => {
    const path = work + "/" + name + ".toml";
    writeFileSync(path, toml);
    return layout(path);
  };
  // Swap the two inherited columns, and put a lamp between the two frame tables.
  const grown = edit("grown", source
    .replace(/(\[kind\.Frame\.age_group\].*?)(\[kind\.Frame\.posts\].*?)(?=\[kind\.Net\])/s, "$2$1")
    .replace("[kind.Frame.geometry]", '[kind.Frame.paint]\nholds = "text"\nabout = "Its colour."\n\n[kind.Frame.geometry]')
    .replace(/(\[kind\.Net\].*?)(\[kind\.Slide\].*?)(?=\[kind\.Post\])/s, '$2[kind.Lamp]\nabout = "A light."\n\n$1'));
  const choice = edit("choice", source.replace('"toddlers", "all"', '"toddlers", "all", "teens"'));
  const child = edit("child", source + '\n[kind.Swing]\nis = "Frame"\nabout = "A hanging seat."\n');
  const meaning = edit("meaning", source.replace("Who it is made for.", "Who actually rode it."));
  const warning = edit("severity", source.replace('holds = "line"', 'holds = "line"\nseverity = "warning"'));
  const removed = edit("no-post-age", source.replace(/\[kind\.Post\.age_group\].*?(?=\[kind\.Post\.carries\])/s, ""));
  assert.equal(meaning.digest, original.digest);
  assert.notEqual(grown.digest, original.digest);
  const positions = schema => schema.kinds.map(k => k.name);
  assert(positions(grown).indexOf("slide") < positions(grown).indexOf("net"));
  const fields = grown.kinds.find(k => k.name === "frame").properties.map(p => p.name);
  assert(fields.includes("paint") && fields.indexOf("posts") < fields.indexOf("age_group"));

  const data = JSON.parse(readFileSync("tests/park/results.json"));
  data.net.push({ ...data.slide[0], id: "N", age_group: "all" });
  const rows = JSON.stringify(data);
  data.slide[0].paint = "red";
  data.lamp = [{ id: "light" }];
  const more = JSON.stringify(data);
  function judge(schema, rule) {
    const map = openMap(core, JSON.stringify(schema), schema === grown ? more : rows);
    try {
      return rule.all();
    } finally {
      core.drop_map(map);
      rule.close();
    }
  }

  for (const name of names) {
    const compiled = readFileSync(work + "/" + name + ".wasm");
    const file = modules + "/" + name + ".wasm";
    writeFileSync(file, pack(original, compiled));
    const bytes = readFileSync(file);
    const expected = judge(original, new Rule(core, JSON.stringify(original), compiled));
    assert(expected.findings.length && expected.gaps.length);
    assert.throws(() => new Rule(core, JSON.stringify(grown), compiled), /another schema/);
    assert.throws(() => new Rule(core, JSON.stringify(original), bytes), /format 0 is unsupported/);
    const { rule, notes } = open(core, grown, bytes);
    assert.deepEqual(notes, []);
    assert.deepEqual(judge(grown, rule), expected);
    console.log(name, `fits (+${bytes.length - compiled.length} bytes), ${rule.facts.examples} examples, same findings and gaps.`);
    for (const [changed, reason] of [[choice, /age_group.*teens/], [child, /frame.*swing/], [meaning, /age_group.*rode/]]) {
      assert.throws(() => open(core, changed, bytes), error => {
        assert.match(error.message, reason);
        console.log("  build again —", error.message);
        return true;
      });
    }
    // Only post.near uses this selector on the post. post.load names it
    // in an example. frame.support can still judge without it.
    if (name === "post_near") assert.throws(() => open(core, removed, bytes), /needs post.age_group/);
    if (name === "post_load") assert.throws(() => open(core, removed, bytes), /example does not fit/);
    if (name === "frame_support") open(core, removed, bytes).rule.close();
    const noted = open(core, warning, bytes);
    noted.rule.close();
    assert.match(noted.notes.join(" "), /severity warning/);
  }
}

// Warm Node timings for all three together. Exclude file reads and map opening.
function time(core) {
  function median(count, run) {
    const times = [];
    for (let i = -10; i < count; i++) {
      const start = performance.now();
      run();
      if (i >= 0) times.push(performance.now() - start);
    }
    times.sort((a, b) => a - b);
    return ((times[count / 2 - 1] + times[count / 2]) / 2).toFixed(2);
  }
  for (const sketch of [false, true]) {
    const schema = layout(sketch ? work + "/grown.toml" : park);
    const json = JSON.stringify(schema);
    const bytes = names.map(n => readFileSync((sketch ? modules : work) + "/" + n + ".wasm"));
    const load = () => bytes.map(b => {
      if (sketch) return open(core, schema, b).rule;
      const rule = new Rule(core, json, b);
      assert.deepEqual(rule.check(), []);
      return rule;
    });
    const opening = median(50, () => load().forEach(rule => rule.close()));
    const rules = load();
    const map = openMap(core, json, readFileSync("tests/park/results.json", "utf8"));
    const judging = median(200, () => rules.forEach(rule => rule.all()));
    core.drop_map(map);
    rules.forEach(rule => rule.close());
    console.log(sketch ? "sketch" : "current", `open and check ${opening} ms, judge ${judging} ms`);
  }
}

const args = process.argv.slice(2);
const timing = args.length === 1 && args[0] === "--time";
if (!args.length) build();
else if (!timing && args.length !== 2) throw Error("Give a schema.toml and a folder of park sketch modules.");
const core = await loadCore(readFileSync("page/engine.wasm"));
if (timing) time(core);
else if (args.length) check(core, ...args);
else demonstrate(core);
