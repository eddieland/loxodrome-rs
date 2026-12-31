// Compare the jobs of a park with its damaged twin. A whole report alone
// cannot distinguish a pass from a job that was never run.
import "./pieces-engine.mjs";
import assert from "node:assert/strict";
import { readFileSync as read } from "node:fs";
import { draw } from "../bench/maps.mjs";
import { loadCore } from "../page/core.mjs";
import { Measures, Rule, openMap, report } from "../page/rules.mjs";
import { Pieces } from "../page/pieces.mjs";

const n = Number(process.env.PARK_CASES ?? 48);
const layout = read("target/park.json", "utf8");
const core = await loadCore(read("page/engine.wasm"));
const names = [
  "post_near", "post_load", "post_clear", "post_room", "post_passage",
  "chute_ends", "net_tested", "slide_total", "chute_drops", "post_rope",
];
const bytes = names.map(name => read("target/" + name + ".py.wasm"));
const module = read("tests/park/measures/park-measures.wasm");
const measures = new Measures(core, layout, module);
const rules = bytes.map(b => new Rule(core, layout, b, [measures]));
const pieces = new Pieces(await loadCore(read("page/pieces.wasm")), layout, [...bytes, module]);

function check(rows, cuts) {
  const data = JSON.stringify(rows);
  const map = openMap(core, layout, data);
  const whole = report(core, rules);
  core.drop_map(map);
  const {plan, rows: parts} = pieces.cut(data, cuts);
  const replies = plan.pieces.map((piece, i) => pieces.work(piece, parts[i]));
  const result = pieces.join(plan, replies.reverse());
  assert.deepEqual(whole.stopped, []);
  assert.deepEqual(result.report, whole);
  return new Map(result.jobs.map(job => [names[job.rule] + "/" + job.first, job]));
}

let comparisons = 0, findings = 0, gaps = 0, retained = 0;
const exercised = new Set();
function pair(seed) {
  const {rows} = draw(seed * 191, 2 + seed % 3);
  const i = (17 * seed) % rows.slide.length;
  const post = rows.post[2 * i], other = rows.post[2 * i + 1];
  const slide = rows.slide[i], net = rows.net[i], pit = rows.pit[i], chute = rows.chute[i];
  const [x, y] = post.geometry;
  const cuts = [[x - 1, x, x + 1, x + 4000], [y - 1, y, y + seed % 8000 + 1]];
  rows.corner = [{id:"old", part_of:null}, {id:"inner", part_of:"old"}];
  post.age_group = other.age_group = net.age_group = slide.age_group = "toddlers";
  net.tested_with = 5;
  net.corner = seed % 16 === 9 ? "inner" : null;
  chute.geometry.forEach((point, i) => { point[2] = [2500, 2200, 0][i]; });
  pit.depth = 100;
  other.geometry = [x + 80000, y];
  const at = dy => [[x - 10000, y + dy], [x + 10000, y + dy]];
  const delta = 500 + seed * 104729 % 11000;
  const test = seed % 16;
  if ([3, 4, 14].includes(test)) {
    // The known first neighbour can itself be a pass or a finding.
    slide.geometry = at(delta + (seed & 16 ? 4500 : 0));
    net.geometry = test === 14 ? slide.geometry : at(16500);
    slide.posts = net.posts = [other.id];
  }
  if (test === 2) {
    rows.slide.push({...slide, id:"second", geometry:at(50000)});
    net.posts = [other.id];
  }
  if (test === 5) other.geometry = [x, y + 500];
  const before = check(rows, cuts);
  const broken = test === 14 ? slide : net;
  const missing = ["net", "slide", null, null, null, null, "post", "pit", null, "corner"][test];
  const removed = new Set(missing ? rows[missing].map(row => row.id) : []);
  if (missing) delete rows[missing];
  else switch (test) {
    case 2: delete slide.posts; break;
    case 3: case 14: broken.age_group = "typo"; break;
    case 4: slide.age_group = "typo"; break;
    case 5: other.geometry = [x, 91000000000]; break;
    case 8: post.age_group = "typo"; break;
    case 10: pit.depth = "deep"; break;
    case 11: slide.geometry = []; break;
    case 12: delete chute.into; break;
    case 13: net.posts = 42; break;
    case 15: rows.units.net.tested_with = "stones"; break;
    default: assert.fail(test);
  }
  const after = check(rows, cuts);
  const expect = (name, id, reason, about) => {
    const key = name + "/" + id, job = after.get(key);
    assert.equal(job.status, "no_verdict", key);
    if (reason) assert.equal(job.reason, reason, key);
    if (about) assert.deepEqual(job.missing, [about], key);
    exercised.add(name);
  };
  if (test < 2) {
    for (const name of ["post_load", "post_clear", "post_room", "post_passage", "post_rope"]) {
      expect(name, post.id, "missing_table", missing);
    }
  }
  if (test === 2) {
    assert.equal(before.get("post_load/" + post.id).status, "findings");
    expect("post_load", post.id, "unknown_incoming", slide.id);
    expect("post_near", slide.id);
  }
  // On a tie the net id sorts before the rejected slide id.
  if (test === 3 || test === 14) {
    const key = "post_clear/" + post.id;
    assert.notEqual(before.get(key).status, "no_verdict");
    assert.equal(after.get(key).status, before.get(key).status);
    expect("post_room", post.id, "schema", broken.id);
    retained++;
  }
  if ([4, 5, 11].includes(test)) expect("post_clear", post.id, "schema");
  if (test === 6) expect("post_near", slide.id, "missing_table", "post");
  if (test === 7) {
    expect("chute_ends", chute.id, "missing_table", "pit");
    expect("chute_drops", chute.id, "missing_table", "pit");
  }
  if (test === 8) {
    expect("slide_total", slide.id);
    // The rejected support is outside the other post's search for posts.
    // Its id still tells us which frames the other post carries.
    for (const name of ["post_clear", "post_room"]) {
      const key = name + "/" + other.id;
      assert.equal(after.get(key).status, before.get(key).status, key);
      assert.deepEqual(after.get(key).said, before.get(key).said, key);
    }
  }
  if (test === 9) expect("net_tested", net.id, "missing_table", "corner");
  if (test === 15) expect("net_tested", net.id, "schema");
  for (const [key, a] of before) {
    const b = after.get(key);
    if (!b) {
      // There is no longer an owner when its entire table disappeared.
      assert.ok(removed.has(a.first), key);
      continue;
    }
    comparisons++;
    if (a.status === "findings") findings++;
    if (a.status === "no_verdict") gaps++;
    if (b.status === "no_verdict") {
      assert.ok(b.reason);
      assert.ok(!["input_budget", "unplanned_read", "missing_rows", "missing_reply"].includes(b.reason), key);
    } else {
      assert.equal(b.status, a.status, key);
      assert.deepEqual(b.said, a.said, key);
    }
  }
}

for (let seed = 0; seed < n; seed++) {
  try { pair(seed); }
  catch (error) { console.error("Park seed", seed); throw error; }
}
assert.equal(exercised.size, names.length);
assert.ok(findings > 0 && gaps > 0 && retained > 0);
console.log(n, "paired parks,", comparisons, "surviving jobs including", findings, "findings and", gaps,
  "gaps before damage, no false passes,", retained, "unaffected nearest answers");
