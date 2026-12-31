// Compare a damaged park with its complete twin. Ask about passes as well
// as findings. Compare each job (including links and emissions) by owner.
import "./pieces-engine.mjs";
import assert from "node:assert/strict";
import { readFileSync as read } from "node:fs";
import { draw } from "../bench/maps.mjs";
import { loadCore } from "../page/core.mjs";
import { Rule, openMap, report } from "../page/rules.mjs";
import { Pieces } from "../page/pieces.mjs";

const core = await loadCore(read("page/engine.wasm"));
const layout = read("target/park.json", "utf8");
const names = ["post_near", "post_load", "post_clear", "post_room", "net_tested", "chute_ends", "chute_run"];
const modules = names.map(file => read("target/" + file + ".py.wasm"));
const rules = modules.map(bytes => new Rule(core, layout, bytes));
const pieces = new Pieces(await loadCore(read("page/pieces.wasm")), layout, modules);

function check(rows, cuts) {
  const text = JSON.stringify(rows);
  const map = openMap(core, layout, text);
  const whole = report(core, rules);
  core.drop_map(map);
  const {plan, rows: parts} = pieces.cut(text, cuts);
  const replies = plan.pieces.map((piece,i) => pieces.work(piece, parts[i])).reverse();
  const result = pieces.join(plan, replies);
  assert.deepEqual(whole.stopped, []);
  assert.equal(JSON.stringify(result.report), JSON.stringify(whole));
  return result;
}

const total = new Set();
for (let seed = 1; seed <= 120; seed++) {
  const { rows } = draw(seed, 2 + seed % 7);
  const index = (seed * 17) % rows.net.length;
  const net = rows.net[index], slide = rows.slide[index];
  const [x,y] = slide.geometry[0];
  const cuts = [[x-1,x,x+1,x+4000],[y,y+1]];
  // The net and slide share a post. A third post is within the reach of
  // both searches. A different group is outside it.
  const post = rows.post[2*index], near = rows.post[2*index+1];
  net.age_group = slide.age_group = "toddlers";
  net.tested_with = seed%4 ? 10 : 100;
  near.geometry = [x+400,y+900];
  // An independent net alternates between a certain pass and a finding.
  const control = rows.net[(index + 1) % rows.net.length];
  control.tested_with = seed % 2 ? 500 : 1;
  const before = check(rows, cuts);
  assert.deepEqual(before.report.problems, []);
  const [row, key, value] = [
    [net,"age_group","typo"], [post,"age_group","typo"],
    [slide,"posts",42], [near,"geometry",[0,91000000000]],
    [rows.pit[index],"depth","deep"], [rows.chute[index],"is_wet","yes"],
    [net,"tested_with","heavy"], [slide,"geometry",[[0,1]]],
  ][seed%8];
  row[key] = value;
  const after = check(rows, cuts);
  assert.equal(after.report.findings.filter(f=>f.rule.startsWith("schema.")).length,1);
  const job = (result,rule,id) => result.jobs.find(j=>j.rule===rule && j.first===id);
  assert.equal(job(after, 4, control.id).status, seed % 2 ? "passed" : "findings");
  const gap = (rule,id) => {
    const answer = job(after,rule,id);
    assert.equal(answer?.status,"no_verdict",JSON.stringify({seed,rule,id,answer}));
    assert.ok(answer.reason);
    total.add(rule);
  };
  for (const a of before.jobs) {
    const b = job(after,a.rule,a.first);
    assert.ok(b);
    if (b.status !== "no_verdict") {
      assert.equal(b.status,a.status);
      assert.deepEqual(b.said,a.said);
    }
  }
  if (row === net || row === slide) {
    gap(0,row.id);
    gap(1,post.id);
    gap(3,near.id);
    if (row===net) gap(4,net.id);
  }
  if (row === post) {
    gap(0,net.id);
    gap(0,slide.id);
    gap(2,near.id);
  }
  if (row === near) gap(2,post.id);
  if (row === rows.pit[index]) gap(5,rows.chute[index].id);
  if (row === rows.chute[index]) gap(6,row.id);
}
assert.equal(total.size,names.length);
console.log("120 pairs of sound and damaged parks, whole and in pieces");

// A table with no rows supplies evidence. An absent table supplies none.
// Cut the unknown source away from the post to exercise the manifest.
{
  const cuts = [[1], []];
  const slide = id => ({id, geometry:[[90000,0],[120000,0]], posts:["P"], age_group:"toddlers"});
  const rows = {crs:"OGC:CRS84", post:[{id:"P",geometry:[0,0],age_group:null}], slide:[slide("A"),slide("B")], net:[]};
  const load = data => check(data, cuts).jobs.find(j => j.rule === 1);
  assert.equal(load(rows).status, "findings");
  const lost = structuredClone(rows);
  delete lost.slide[1].posts;
  const unsure = load(lost);
  assert.equal(unsure.reason, "unknown_incoming");
  assert.deepEqual(unsure.missing, ["B"]);
  assert.equal(load({...rows,slide:[]}).status, "passed");
  for (const name of ["net","slide","post"]) {
    const partial = structuredClone(rows);
    delete partial[name];
    const {jobs, report} = check(partial, cuts);
    for (const rule of name === "post" ? [0] : [1,2,3]) {
      const affected = jobs.filter(j => j.rule === rule);
      assert.ok(affected.length);
      for (const j of affected) {
        assert.equal(j.reason, "missing_table");
        assert.deepEqual(j.missing, [name]);
        assert.ok(report.gaps.some(g => g.subjects[0] === j.first && g.about === name && !g.cause));
        assert.ok(!report.findings.some(f => f.rule === "schema.missing_target"));
      }
    }
  }
}

// The same rejected id owns links from two different source rows.
{
  const slide = posts => ({id:"S", geometry:[[0,0],[1000,0]], posts});
  const rows = {crs:"OGC:CRS84", post:[{id:"P",geometry:[0,0]},{id:"Q",geometry:[1000,0]}],
    slide:[slide(["P"]),slide(["Q","Q"])], net:[]};
  const {report} = check(rows, [[500],[]]);
  const causes = new Map(report.findings.filter(f => f.rule === "schema.duplicate_id").map(f => [f.row, f.key]));
  assert.equal(causes.size, 2);
  const links = report.gaps.filter(g => g.rule === "post.near");
  assert.deepEqual(links.map(g => [g.subjects[1], g.cause]), [
    ["P", causes.get(1)], ["Q", causes.get(2)], ["Q", causes.get(2)]
  ]);
}
