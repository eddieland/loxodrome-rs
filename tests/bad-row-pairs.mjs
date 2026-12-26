// Compare a damaged park with its complete twin. Ask about passes as well
// as findings. Compare each job (including links and emissions) by owner.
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
  const cuts = [[y,y+1],[x-1,x,x+1,x+4000]];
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
