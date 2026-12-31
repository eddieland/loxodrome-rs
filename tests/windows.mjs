// Surviving jobs are the denominator. A missing first row is never a pass.
// Run with --blind to see the effect of leaving out the covers header.
import "./pieces-engine.mjs";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync as read } from "node:fs";
import { loadCore } from "../page/core.mjs";
import { Rule, openMap, report } from "../page/rules.mjs";
import { Pieces } from "../page/pieces.mjs";

const layout = read("target/park.json", "utf8");
const core = await loadCore(read("page/engine.wasm"));
const postRules = ["post_load", "post_clear", "post_room", "post_pair", "post_depth"];
const names = [...postRules, "frame_posts"];
const options = {recordPasses: true};
const bytes = names.map(name => read("target/" + name + ".rs.wasm"));
const rules = bytes.map(b => new Rule(core, layout, b));
const worker = new Pieces(await loadCore(read("page/pieces.wasm")), layout, bytes, options);

const complete = createHash("sha256");
function jobs(rows, cuts, full = false) {
  const data = JSON.stringify(rows);
  const map = openMap(core, layout, data);
  const whole = report(core, rules, "", [], options);
  if (full) complete.update(JSON.stringify(whole));
  core.drop_map(map);
  assert.deepEqual(whole.stopped, []);
  const cut = worker.cut(data, cuts);
  const replies = cut.plan.pieces.map((p, i) => worker.work(p, cut.rows[i]));
  const joined = worker.join(cut.plan, replies.reverse());
  assert.equal(JSON.stringify(joined.report), JSON.stringify(whole));
  const frames = (rows.net?.length ?? 0) + (rows.slide?.length ?? 0);
  assert.equal(joined.jobs.length, rows.post.length * postRules.length + frames);
  if (rows.covers) assert.ok(!whole.findings.some(f => f.rule === "schema.missing_target"));
  return new Map(joined.jobs.map(job => [names[job.rule] + "/" + job.first, job]));
}

const crs = "OGC:CRS84";
const point = (id, geometry) => ({ id, geometry });
const frame = (id, geometry, posts) => ({ id, geometry, posts, corner: null, age_group: "toddlers" });
const post = [point("P", [0, 0])];
const first = frame("S1", [[0, 0], [1000, 0]], ["P"]);
for (const posts of [undefined, [], ["P"]]) {
  const second = frame("S2", [[90000, 0], [91000, 0]], posts);
  const results = jobs({crs, post, slide: [first, second], net: []}, [[1], []]);
  const load = results.get("post_load/P");
  if (!posts) {
    assert.equal(load.reason, "unknown_incoming");
    assert.deepEqual(load.missing, ["S2"]);
    assert.equal(load.said.gaps[0].about, "S2");
    assert.equal(results.get("post_room/P").status, "passed");
    second.geometry = [[3000, 0], [4000, 0]];
    const near = jobs({crs, post, slide: [first, second], net: []}, [[1], []]);
    for (const rule of ["post_clear", "post_room"]) {
      const job = near.get(rule + "/P");
      assert.equal(job.reason, "missing_link");
      assert.equal(job.said.gaps[0].about, "S2");
      assert.deepEqual(job.said.findings, []);
    }
  } else {
    assert.equal(load.status, posts.length ? "findings" : "passed");
  }
}

let seed = 0x5eed;
function pick(n) {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return Math.floor(seed / 2 ** 32 * n);
}
const blind = process.argv.includes("--blind");
const parks = Number(process.env.PARK_CASES ?? 96);
let compared = 0, missed = 0, retained = 0, gaps = 0, certain = 0, undecided = 0;
const falsePasses = Object.fromEntries(names.map(n => [n, 0]));
for (let sample = 0; sample < parks; sample++) {
  const x = pick(1000000000), y = pick(1000000000);
  const at = (dx, dy = 0) => [x + dx, y + dy];
  const cuts = [[x - pick(80000) - 1, x, x + pick(5000) + 1], [y - 1, y + pick(2000)]];
  const east = pick(1200);
  const width = 200000 + pick(100000);
  const shell = [at(-width,-width), at(east,-width), at(east,width), at(-width,width)];
  const covers = {shell, incoming_m: {"frame.posts": 3}};
  const slide = [frame("A", [at(-2000), at(-1000)], ["P"])];
  const net = [];
  const post = [point("P", at(0)), point("Q", at(east + 1 + pick(11000)))];
  // Everything that links in is within 3 m. All frames lie on one
  // side of the cut. A crossing frame would have to be supplied too.
  slide.push(frame("B", [at(east+100), at(east+1000)], ["P"]));
  net.push(frame("C", [at(east+200), at(east+5000)], ["Q"]));
  const interior = 2 + pick(6);
  for (let i = 0; i < interior; i++) {
    const a = -40000 - pick(width - 80000), b = pick(100000) - 50000;
    const id = "I" + i;
    post.push(point(id, at(a, b)));
    for (let j = pick(4); j > 0; j--) {
      const rows = pick(2) ? net : slide;
      rows.push(frame(id + "-" + j, [at(a,b), at(a+pick(9000),b+3000)], [id]));
    }
  }
  // One known branch and one that can leave the survey. The latter is
  // short on the full map. The window can only rely on the former.
  const [a, b] = post[2].geometry;
  const support = [[a,b], [a+1000,b]];
  slide.push({...frame("known", support, ["I0"]), corner: sample % 2 ? "c1" : "c2"});
  slide.push({...frame("remote", support, ["I0","I0","I0"]), corner: "away"});
  const corner = [{id:"c1",part_of:"c2"}, {id:"c2",part_of:"c3"}, {id:"c3",part_of:null}];
  const full = jobs({crs, post, slide, net, corner: [...corner, {id:"away",part_of:null}]}, cuts, true);
  const window = {crs, corner, post: post.filter(p => p.id !== "Q"), slide: slide.filter(s => s.id !== "B"), net: net.slice(1)};
  if (!blind) window.covers = covers;
  if (sample % 4 === 1) delete window.slide[pick(window.slide.length)].posts;
  if (sample % 4 === 2) delete window[pick(2) ? "slide" : "net"];
  if (sample % 4 === 3) {
    // A tighter window for posts can strand an otherwise supplied frame.
    // Keep extra posts outside the claim, including P.
    const [lost] = window.post.splice(1 + pick(interior), 1);
    const limit = lost.geometry[0] - x - 1;
    covers.kinds = {post: {shell: [at(-width,-width), at(limit,-width), at(limit,width), at(-width,width)]}};
  }
  for (const [key, now] of jobs(window, cuts)) {
    const was = full.get(key);
    assert.ok(was && was.status !== "no_verdict");
    compared++;
    if (now.status === "passed" && was.status !== "passed") {
      missed++;
      falsePasses[names[now.rule]]++;
    }
    if (!blind) {
      // A partial job may retain findings and passes beside its gaps.
      for (const pass of now.said?.passed ?? []) assert.ok(was.said?.passed.includes(pass), pass);
      for (const finding of now.said?.findings ?? []) {
        const original = was.said.findings.find(f => f.key === finding.key);
        if (finding.bound === "lower") {
          assert.equal(finding.rule, "post.depth");
          assert.ok(finding.measured <= original.measured && finding.measured > finding.limit.value);
          certain++;
        } else assert.deepEqual(finding, original);
      }
      if (key === "post_depth/I0" && now.said?.gaps[0]?.about === "corner") {
        assert.equal(now.reason, "outside_coverage");
        assert.deepEqual(now.said.passed, []);
        undecided++;
      }
    }
    if (now.status === "no_verdict") {
      assert.ok(["outside_coverage", "missing_table", "unknown_incoming", "missing_link", "schema"].includes(now.reason), key + ": " + now.reason);
      gaps++;
    } else if (!blind) {
      assert.equal(now.status, was.status, key);
      // The same depth may be a proven lower bound in the cut.
      if (now.said?.findings[0]?.bound === "lower") {
        const {bound, ...finding} = now.said.findings[0];
        assert.deepEqual({...now.said, findings:[finding]}, was.said, key);
      } else assert.deepEqual(now.said, was.said, key);
      retained++;
    }
  }
}
console.log(parks, "window pairs,", compared, "surviving jobs,", missed, "false passes", falsePasses, gaps, "gaps");
console.log("SHA-256 of complete reports", complete.digest("hex"));
if (!blind) {
  assert.equal(missed, 0);
  assert.ok(retained > 0 && gaps > 0);
  if (parks >= 8) assert.ok(certain > 0 && undecided > 0);
  console.log(certain, "certain lower bounds,", undecided, "unfinished walks without a verdict");

  // Exercise the prepared grid and the edge bands in both Wasm hosts.
  // A 2,000-corner survey around the pole starts on the date line.
  const shell = Array.from({length: 2000}, (_, i) => [-180e9 + i * 180e6, 89e9]);
  const covers = {shell, incoming_m: {"frame.posts": 3}};
  const posts = [point("center", [0, 90e9]), point("rim", shell[0])];
  const polar = jobs({crs, covers, post: posts, slide: [], net: []}, [[0], []]);
  for (const name of postRules) {
    assert.equal(polar.get(name + "/center").status, "passed");
    assert.equal(polar.get(name + "/rim").reason, "outside_coverage");
  }
}
