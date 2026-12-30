// Pass the root of a built v0.1.0 checkout. See docs/nearest.md.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { loadCore } from "../page/core.mjs";
import { Measures, Rule, ask, openMap, report } from "../page/rules.mjs";

const old = process.argv[2];
const engines = await Promise.all([old, "."].map(root => loadCore(readFileSync(join(root, "page/engine.wasm")))));
const jsonFiles = dir => readdirSync(dir).filter(f => f.endsWith(".json")).sort().map(f => readFileSync(join(dir, f), "utf8"));

// Favour close decisions. Vary the endpoint by up to half a millimetre,
// mix in unrelated lines, and draw once for both engines.
function samples(core) {
  let seed = 71071;
  const random = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 2 ** 32;
  return Array.from({length: 256}, (_, i) => {
    const lat = random() * 160 - 80, lon = random() * 360 - 180, turn = random() * 360;
    const xy = (x, y) => {
      const p = core.place_at(lat, lon, turn, x, y);
      return [core.place_lon_ndeg(p), core.place_lat_ndeg(p)];
    };
    const d = 0.4 + random() * 0.3;
    const from = xy(d, d);
    const right = i % 3 ? [xy(0, 0), xy(d, -d), xy(2*d, (random() - 0.5) / 1000)] :
      Array.from({length: i % 25 + 2}, () => xy(random() * 2, random() * 2));
    const slide = (id, geometry) => ({id, geometry, posts: ["P"], age_group: null, corner: null});
    return JSON.stringify({crs: "OGC:CRS84", post: [{id: "P", geometry: from, age_group: null}],
      slide: [slide("A", [from, xy(d, d+1)]), slide("B", right)], net: [], chute: [], pit: []});
  });
}

const random = samples(engines[0]);
// Reports cannot expose every fraction of a unit. Compare the raw
// distance and profile values too. Remeasure both pins to demonstrate
// what would happen to an author who used the pin in a comparison.
function probe(core, layout, rows, display) {
  const map = openMap(core, layout, rows);
  const kind = JSON.parse(layout).kinds.find(k => k.name === "slide").number;
  const [a, b] = ask(core, "things", "", kind);
  core.begin(a, -1);
  const p = core.place_on(a, 0);
  const pin = (display ? core.nearest_pin : core.line_nearest)(b, p);
  const point = place => [core.place_lon_ndeg(place), core.place_lat_ndeg(place)];
  const values = [core.distance_to_thing(p, b), core.thing_distance(a, b)];
  const pins = [point(pin)];
  const side = n => {
    const list = core.list_new();
    core.list_add(list, n);
    return list;
  };
  for (const field of [0, 3]) {
    const profile = core.along_open(field, side(a), side(b));
    for (const how of [0, 1, 2]) {
      const r = (display ? core.along_pin : core.along_read)(profile, how, 0);
      assert(r >= 0);
      values.push(core.reading_length(r, 0));
      pins.push(point(core.reading_place(r, 0)), point(core.reading_place(r, 1)));
    }
  }
  assert(values.every(Number.isFinite));
  const between = core.place_distance(p, pin);
  core.drop_map(map);
  return {values, pins, between};
}

let tenth = 0, rounded = 0;
const layout = readFileSync(join(old, "target/park.json"), "utf8");
for (const rows of random) {
  const strict = probe(engines[0], layout, rows, false);
  assert.deepEqual(probe(engines[1], layout, rows, false), strict);
  const display = probe(engines[1], layout, rows, true);
  assert.deepEqual(display.values, strict.values);
  if (Math.abs(display.between - strict.between) >= 100) tenth++;
  if (Math.round(display.between / 1000) !== Math.round(strict.between / 1000)) rounded++;
}
console.log("remeasuring pins", {tenth, rounded});

for (const frozen of [true, false]) {
  const dir = frozen ? "target/frozen" : "target";
  const schema = readFileSync(join(old, dir, frozen ? "schema.json" : "park.json"), "utf8");
  const maps = jsonFiles(join(old, frozen ? "tests/frozen/data" : "tests/park"));
  for (const lang of ["py", "ts", "rs"]) {
    const modules = readdirSync(join(old, dir)).filter(name => name.endsWith(`.${lang}.wasm`)).sort();
    assert(modules.length >= (frozen ? 12 : 30));
    const faults = /^post_(counts|doubles|fills|keeps|stops)\./;
    const checks = [];
    const runs = engines.map(core => {
      const measures = frozen ? [] : [new Measures(core, schema, readFileSync(join(old, "tests/park/measures/park-measures.wasm")))];
      const diagnostics = {};
      const rules = modules.flatMap(name => {
        const rule = new Rule(core, schema, readFileSync(join(old, dir, name)), measures);
        if (faults.test(name)) {
          // Keep deliberate overflow, budget and persistent-state fixtures
          // in the example comparison only.
          try {
            diagnostics[name] = rule.check();
          } catch (error) {
            diagnostics[name] = error.message;
          }
          rule.close();
          return [];
        }
        assert.deepEqual(rule.check(), []);
        return [rule];
      });
      checks.push(diagnostics);
      return rows => {
        const map = openMap(core, schema, rows);
        const result = report(core, rules, "", [], {recordPasses: true});
        core.drop_map(map);
        return result;
      };
    });
    assert.deepEqual(checks[0], checks[1]);
    const count = modules.length - Object.keys(checks[0]).length;
    for (const batch of frozen ? [maps] : [maps, random]) {
      let findings = 0, gaps = 0, passed = 0, stopped = 0;
      for (const rows of batch) {
        const [before, after] = runs.map(run => run(rows));
        assert.deepEqual(after, before);
        for (const part of [before, before.tried]) {
          findings += part.findings.length;
          gaps += part.gaps.length;
          passed += part.passed.length;
          stopped += part.stopped.length;
        }
      }
      console.log(frozen ? "frozen" : batch === random ? "random" : "park", lang, count, batch.length,
                  {findings, gaps, passed, stopped});
    }
  }
}

// Separately compare the two park rules that explicitly adopted display pins.
// Compare all fields but the build identities and the chosen positions.
const core = engines[1];
const schema = readFileSync(join(old, "target/park.json"), "utf8");
for (const lang of ["py", "ts", "rs"]) {
  const rules = [old, "."].map(root => ["post_near", "post_passage"].map(name => {
    const rule = new Rule(core, schema, readFileSync(join(root, "target", name + "." + lang + ".wasm")));
    assert.deepEqual(rule.check(), []);
    return rule;
  }));
  for (const batch of [jsonFiles(join(old, "tests/park")), random]) {
    let moved = 0, findings = 0;
    for (const rows of batch) {
      const map = openMap(core, schema, rows);
      const [a, b] = rules.map(pair => report(core, pair, "", [], {recordPasses: true}));
      core.drop_map(map);
      const pins = result => {
        delete result.builds;
        return [result, result.tried].flatMap(part => {
          assert.deepEqual(part.stopped, []);
          return part.findings.map(f => {
            const positions = [f.at, f.shown];
            delete f.at;
            delete f.shown;
            return positions;
          });
        });
      };
      const before = pins(a), after = pins(b);
      assert.deepEqual(a, b);
      findings += before.length;
      moved += before.filter((p, i) => JSON.stringify(p) !== JSON.stringify(after[i])).length;
    }
    console.log("opt in", lang, batch.length, {findings, moved});
  }
}
