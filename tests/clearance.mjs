// Exhaust the independent support choices. Compare complete written findings,
// including their subjects and pins, on the same map whole and in pieces.
import assert from "node:assert/strict";
import { readFileSync as read } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Pieces } from "../page/pieces.mjs";
import { Rule, openMap, report } from "../page/rules.mjs";

const schema = read("target/park.json", "utf8");
const core = await loadCore(read("page/engine.wasm"));
const options = { recordPasses: true };
const crs = "OGC:CRS84";
const post = [{ id: "P", geometry: [0, 0] }, { id: "Q", geometry: [90000, 0] }];
let seed = 7531;
function pick(n) {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return Math.floor(seed / 2 ** 32 * n);
}

// A nanodegree north is about 0.111 mm. Cluster rows at zero, on
// opposite sides of a rounding boundary and around the active limit.
function park(sample, limit) {
  const unknown = 1 + sample % 4;
  const edge = Math.round(limit / 0.110574);
  const around = [0, 4, 5, edge, pick(18000)][sample % 5];
  const frames = [];
  const size = unknown + pick(4);
  for (let i = 0; i < size; i++) {
    const y = (pick(2) ? 1 : -1) * (pick(4) ? around + pick(8) : pick(19000));
    const id = String.fromCharCode((pick(2) ? 65 : 83) + i);
    const geometry = [[-5000, y], [5000, y + pick(2)]];
    // The schema requires at least one support. An empty list is too short.
    const missing = (sample + i) % 2 ? [] : undefined;
    const posts = i < unknown ? missing : [pick(2) ? "P" : "Q"];
    frames.push({ id, geometry, posts });
  }
  return frames;
}

const byKey = (rows, key) => rows.find(row => row.key === key);
function compare(partial, complete, ids, key) {
  const outcomes = complete.map(r => byKey(r.findings, key));
  const actual = byKey(partial.findings, key);
  const gap = byKey(partial.gaps, key);
  // A list matters exactly when flipping that bit alone changes the answer
  // in at least one completion. Compare every edge of the cube.
  const answers = outcomes.map(f => f?.measured);
  const matter = ids.filter((_, bit) => answers.some((a, i) => a !== answers[i ^ (1 << bit)]));
  if (matter.length) {
    assert.equal(actual, undefined);
    assert.equal(gap?.reason, "missing_link");
    assert.ok(matter.includes(gap.about));
    assert.deepEqual((gap.missing ?? [gap.about]).toSorted(), matter.toSorted());
    assert.ok(!partial.passed.includes(key));
  } else {
    assert.equal(gap, undefined);
    for (const answer of outcomes) assert.deepEqual(actual, answer);
    // A carried frame has no comparison. If any completion compares and
    // passes, a certain pass must be recorded on the partial map too.
    assert.equal(partial.passed.includes(key), complete.some(r => r.passed.includes(key)));
  }
}

let maps = 0, completions = 0;
for (const limit of [1500, 500, 2000]) {
  const profile = limit === 1500 ? "" : `[shared]\nversion=2\nwhy="test"\npassage_mm=${limit}`;
  const languages = [];
  for (const ext of ["py", "ts", "rs"]) {
    const bytes = ["post_clear", "post_room"].map(name => read(`target/${name}.${ext}.wasm`));
    const rules = bytes.map(b => new Rule(core, schema, b, [], { profile }));
    const pieces = new Pieces(await loadCore(read("page/pieces.wasm")), schema, bytes, { profile, ...options });
    languages.push({ rules, pieces });
  }
  function judge(slide) {
    const data = JSON.stringify({ crs, post, slide, net: [] });
    const map = openMap(core, schema, data);
    let first;
    for (const { rules, pieces } of languages) {
      const whole = report(core, rules, profile, [], options);
      assert.deepEqual(whole.stopped, []);
      const { plan, rows } = pieces.cut(data, [[1, 45000], [-1, 1]]);
      const replies = plan.pieces.map((piece, i) => pieces.work(piece, rows[i]));
      const joined = pieces.join(plan, replies.reverse());
      assert.deepEqual(joined.report, whole);
      const gap = byKey(whole.gaps, "post.clear/P");
      if (gap) {
        const job = joined.jobs.find(j => j.rule === 0 && j.first === "P");
        assert.deepEqual(job.missing, gap.missing);
      }
      first ??= whole;
      assert.deepEqual(whole, first);
    }
    core.drop_map(map);
    return first;
  }
  for (let sample = 0; sample < 64; sample++) {
    const frames = park(sample, limit);
    if (limit === 1500 && sample === 0) {
      frames.splice(0, frames.length, ...[0, 0, 1].map((y, i) => ({
        id: "ABC"[i], geometry: [[-5000, y], [5000, y]], posts: i === 2 ? ["Q"] : undefined,
      })));
    }
    const ids = frames.filter(f => !f.posts?.length).map(f => f.id);
    const partial = judge(frames);
    const complete = [];
    for (let mask = 0; mask < 1 << ids.length; mask++) {
      const full = judge(frames.map(f => {
        const bit = ids.indexOf(f.id);
        return bit < 0 ? f : { ...f, posts: [mask & (1 << bit) ? "P" : "Q"] };
      }));
      assert.deepEqual(full.gaps, []);
      complete.push(full);
    }
    if (limit === 1500 && sample === 0) {
      const finding = byKey(partial.findings, "post.clear/P");
      assert.equal(finding.measured, 0);
      assert.deepEqual(finding.subjects, ["P"]);
    }
    compare(partial, complete, ids, "post.clear/P");
    for (const { id } of frames) compare(partial, complete, ids, "post.room/P@" + id);
    completions += complete.length;
    maps++;
  }
  for (const { rules, pieces } of languages) {
    pieces.close();
    for (const rule of rules) rule.close();
  }
}
console.log(maps, "partial parks and", completions, "completions agree in three languages, whole and in pieces");
