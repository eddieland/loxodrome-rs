// All maps are invented. Keep the ordinary report as the independent oracle.
import "./root.mjs";
import { compiled } from "./same.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { draw } from "../bench/maps.mjs";
import { loadCore } from "../page/core.mjs";
import { Measures, Rule, openMap, report } from "../page/rules.mjs";
import { judge } from "../page/index.mjs";
import { Pieces } from "../page/pieces.mjs";
import { sayMore } from "./say-more.mjs";

const core = await loadCore(readFileSync("page/pieces.wasm"));
const plain = await loadCore(readFileSync("page/engine.wasm"));
assert.equal(plain.inspect, undefined);
assert.equal(typeof core.inspect, "function");
const schema = readFileSync("target/park.json","utf8");
const profile = `["net.tested"]
version = 1
why = "test"
except = [{ where = {corner = "A"}, min_weight_kg = 190 }]`;
const measure = "tests/park/measures/park-measures.wasm";
// Unlocated seats stay in incoming order. Their search gaps are local
// even if the centre was read before opening the emission.
const seats = execFileSync(".venv/bin/python", ["tests/test_table_search.py", "target/seats", "seats"]);
for (const {layout, rows, modules, expected} of JSON.parse(seats)) {
  for (const file of modules) {
    const bytes = [readFileSync(file)];
    const options = {recordPasses:true};
    const whole = await judge(layout, rows, bytes, options);
    const worker = new Pieces(core, layout, bytes, options);
    const cut = worker.cut(rows, [[0], []]);
    const replies = cut.plan.pieces.map((p,i)=>worker.work(p,cut.rows[i]));
    assert.deepEqual(worker.join(cut.plan,replies).report, whole);
    assert.deepEqual(whole.stopped, []);
    for (const [key, value] of Object.entries(expected)) assert.deepEqual(whole[key], value);
  }
}

const cases = [];
const files = ["net_tested","post_near","post_clear","post_load","post_passage","pit_size","chute_drops","chute_ends","slide_total","chute_grade","post_room","chute_run"];
let seed = 454;
const pick = (n) => (seed = (Math.imul(seed,1664525)+1013904223) >>> 0) % n;

function check(ruleSet, rules, data, cuts, owners = {}, options = {}) {
  const map = openMap(plain,schema,data);
  const whole = report(plain,rules,profile,[],options);
  assert.deepEqual(whole.stopped, []);
  assert.deepEqual(whole.tried.stopped, []);
  const before=core.selected();
  const {plan,rows}=ruleSet.cut(data,cuts,4096,owners);
  const replies=plan.pieces.map((p,i)=>ruleSet.work(p,rows[i])).reverse();
  assert.equal(core.selected(),before);
  assert.equal(plain.selected(),map);
  const result=ruleSet.join(plan,replies);
  assert.equal(result.jobs.length,plan.pieces.flatMap(p=>p.jobs).length);
  assert.equal(JSON.stringify(result.report),JSON.stringify(whole));
  plain.drop_map(map);
  return {data,cuts,owners,plan,rows,replies,report:result.report,profile};
}

for(const lang of ["py","rs","ts"]){
  const modules = files.map(name=>"target/"+name+"."+lang+".wasm").concat(measure);
  const bytes = modules.map(file=>readFileSync(file));
  const own = new Measures(plain,schema,bytes.at(-1));
  const rules = bytes.slice(0,-1).map(b=>new Rule(plain,schema,b,[own],{profile}));
  const worker=new Pieces(core,schema,bytes,{profile});
  assert.equal(worker.inputs[0].links.length,0);
  assert.notEqual(worker.inputs[1].each,null);
  assert.equal(worker.inputs[2].reach_um,2000000);
  assert.ok(worker.inputs[4].links.length>0);
  assert.ok(worker.inputs[6].links.length>0);
  // Cross hosts with two link gaps, arithmetic, explicit refusal and two
  // findings from one call, in addition to the random maps.
  const answers=check(worker,rules,readFileSync("tests/park/results.json","utf8"),[[0],[100000]]);
  cases.push({...answers,modules});
  // A rejected slide crosses the host boundary as signed evidence. Its
  // reverse links and footprint must reach workers for both posts.
  const damaged = readFileSync("tests/park/three.json", "utf8");
  const rows = JSON.parse(damaged);
  rows.slide[0].age_group = "misspelled";
  const incomplete = check(worker, rules, JSON.stringify(rows), [[50000], []]);
  const invalidChoice = incomplete.report.findings.find(f => f.rule === "schema.invalid_choice");
  assert.deepEqual(invalidChoice.subjects, ["A@/%"]);
  assert.equal(invalidChoice.key, "schema.invalid_choice/A%40%2F%25@age_group");
  assert.ok(incomplete.report.gaps.some(g => g.rule === "post.load" && g.subjects[0] === "Q" && g.about === "A@/%"));
  assert.ok(incomplete.report.gaps.some(g => g.rule === "post.room" && g.subjects[0] === "P@/%" && g.about === "A@/%"));
  cases.push({...incomplete,modules});
  // Membership uses the ids on A. Following the very same link needs Q.
  const supports = JSON.parse(damaged);
  const cuts = [[50000], []];
  const clearance = result => result.report.findings.filter(f => f.rule === "post.clear" && f.subjects[0] === "P@/%");
  const original = clearance(check(worker, rules, damaged, cuts));
  assert.deepEqual(original.map(f => f.measured), [498]);
  supports.post[1].age_group = "invalid";
  const rejected = check(worker, rules, JSON.stringify(supports), cuts);
  assert.deepEqual(clearance(rejected), original);
  assert.ok(rejected.report.gaps.some(g => g.rule === "post.near" && g.about === "Q"));
  cases.push({...rejected, modules});
  supports.slide[0].posts.push("P@/%");
  assert.deepEqual(clearance(check(worker, rules, JSON.stringify(supports), cuts)).map(f => f.subjects[1]), ["B%40/@"]);
  for (const posts of [[], undefined]) {
    supports.slide[0].posts = posts;
    const unknown = check(worker, rules, JSON.stringify(supports), cuts);
    assert.deepEqual(clearance(unknown), []);
    assert.ok(unknown.report.gaps.some(g => g.rule === "post.clear" && g.subjects[0] === "P@/%"));
  }
  const farther = JSON.parse(damaged);
  farther.slide[1].age_group = "misspelled";
  const prefix = check(worker, rules, JSON.stringify(farther), [[0], [0]]).report;
  assert.deepEqual(prefix.findings.find(f => f.rule === "post.clear").subjects, ["P@/%", "A@/%"]);
  assert.ok(prefix.gaps.some(g => g.rule === "post.room" && g.about === "B%40/@"));
  assert.ok(!prefix.findings.some(f => f.rule === "post.room"));
  for(let i=0;i<36;i++){
    const {rows,edit}=draw(pick(1<<30), 2+pick(10));
    const [x,y]=rows.post[0].geometry;
    // Cut on corners, through areas and along lines. Sub-millimetre slivers.
    const cuts=[[x,x+1,x+pick(400000)+2,x+2000000,x+5500000],[y-1,y,y+1,y+30000]];
    if(i%2===0) rows.slide[0].posts.push(rows.post[0].id);
    if(i%3===0) {
      rows.corner=[{id:"old",part_of:null},{id:"A",part_of:"old"}];
      rows.net[0].corner="A";
    }
    if(i%4===0) rows.slide[0].geometry=[[x-50000000,y],[x+50000000,y]];
    const one=check(worker,rules,JSON.stringify(rows),cuts);
    if(i===0) cases.push({...one,modules});
    if(i%5===0) {
      rows.post[0]=edit.post[0];
      const changed=check(worker,rules,JSON.stringify(rows),cuts);
      assert.throws(()=>worker.join(changed.plan,one.replies),/stale|unexpected/);
    }
    if(i===1) {
      const damaged=structuredClone(one);
      const [piece]=damaged.plan.pieces;
      // Withhold the same nearby chute in each language. Its distant pit
      // can sort first in the inventory but neither post rule follows into.
      const lost=rows.chute[0].id;
      const without=id=>damaged.rows[0].filter(r=>JSON.parse(r)[1].id!==id);
      const left=without(lost);
      const result=worker.work(piece,left);
      const noPit=worker.work(piece,without(rows.pit[0].id));
      const affected=piece.jobs.filter(j=>j.need.includes(lost));
      assert.equal(affected.length,2);
      for(const job of affected){
        const a=result.answers.find(a=>a.ordinal===job.ordinal);
        assert.equal(a.status,"no_verdict");
        assert.deepEqual(a.missing,[lost]);
        assert.equal(noPit.answers.find(a=>a.ordinal===job.ordinal).status,"passed");
      }
      assert.throws(()=>worker.work(piece,[...left,left[0]??"invalid"]),/twice|expected/);
      assert.throws(()=>worker.join(one.plan,[one.replies[0],one.replies[0]]),/repeated/);
      const lostPiece=worker.join(one.plan,one.replies.slice(1));
      assert.ok(lostPiece.jobs.some(a=>a.reason==="missing_piece"));
      const bad=structuredClone(piece);
      bad.jobs[0].need=[];
      assert.throws(()=>worker.work(bad,left),/manifest/);
    }
  }
  const part=(id,posts,x)=>({id,geometry:[[x,0],[x+20000,0]],posts,corner:null,age_group:"all"});
  // Only repeated occurrences of the same pair share a key.
  const data=JSON.stringify({
    crs:"OGC:CRS84",post:[{id:"B/C",geometry:[900000,0]},{id:"C",geometry:[-900000,0]}],
    slide:[part("A",["B/C","B/C"],500000),part("A/B",["C"],-500000)],
    net:[],pit:[],chute:[],corner:[]
  });
  const overlap=check(worker,rules,data,[[0],[]]);
  const links = report => report.findings.filter(f => f.rule === "post.near").map(f => f.key);
  assert.deepEqual(links(overlap.report), ["post.near/A%2FB/C", "post.near/A/B%2FC", "post.near/A/B%2FC"]);
  const absent = worker.join(overlap.plan, []).report.gaps.filter(g => g.rule === "post.near");
  assert.deepEqual(absent.map(g => g.key), links(overlap.report));
  // A search with no hits can acquire a neighbour across a cut.
  const point=(id,x)=>({id,geometry:[x,0],age_group:null});
  const points={crs:"OGC:CRS84",post:[point("here",-10)],net:[],slide:[]};
  const lonely=check(worker,rules,JSON.stringify(points),[[0],[]]);
  const clear=(result)=>result.report.findings.filter(f=>f.rule==="post.clear");
  assert.equal(clear(lonely).length,0);
  points.post.push(point("new",10));
  const pair=check(worker,rules,JSON.stringify(points),[[0],[]]);
  assert.equal(clear(pair).length,2);
  assert.throws(()=>worker.join(pair.plan,lonely.replies),/stale/);
  const changed=new Pieces(core,schema,bytes);
  assert.throws(()=>changed.work(pair.plan.pieces[0],pair.rows[0]),/rules/);
  changed.close();
  const doubtful=worker.cut(JSON.stringify({...points,slide:[part("unknown",undefined,1)]}),[[0],[]]);
  const receipts=doubtful.plan.pieces.map((piece,i)=>worker.work(piece,doubtful.rows[i]));
  const unsure=worker.join(doubtful.plan,receipts).jobs.find(j=>j.rule===3 && j.first==="here");
  assert.equal(unsure.reason,"unknown_incoming");
  assert.deepEqual(unsure.missing,["unknown"]);
  // Every host must receive the source window, even on an empty table.
  // Both posts are in the common outline. Only P's net search leaves it.
  const square = east => [[-200000,-200000],[east,-200000],[east,200000],[-200000,200000]];
  const covers = {shell:square(300000), kinds:{net:{shell:square(100000)}}, incoming_m:{"frame.posts":3}};
  const window = {crs:"OGC:CRS84", covers, post:[point("P",99000),point("I",0)], net:[], slide:[]};
  const overrides = {P:[0,1]};
  const borders = [[0,50000], [0]];
  const snapshot = JSON.stringify(window);
  const moved = check(worker,rules,snapshot,borders,overrides);
  assert.deepEqual(moved.plan.pieces.map(p => p.owner), [[0,1],[1,1]]);
  for (const p of moved.plan.pieces) {
    assert.deepEqual(JSON.parse(p.header).covers, covers);
    assert.ok(p.jobs.every(j => j.first === (p.owner[0] ? "I" : "P")));
  }
  const edge = moved.report.gaps.filter(g => g.reason === "outside_coverage");
  assert.ok(edge.length > 0);
  assert.ok(edge.every(g => g.about === "net" && g.subjects[0] === "P"));
  assert.ok(edge.some(g => g.rule === "post.load"));
  assert.ok(edge.some(g => g.rule === "post.room"));
  const normal = check(worker,rules,snapshot,borders);
  assert.equal(JSON.stringify(normal.report),JSON.stringify(moved.report));
  assert.throws(() => worker.join(moved.plan,normal.replies), /stale|unexpected/);
  for (const cell of [[-1,0],[3,0],[0,2],[0.5,1]]) {
    assert.throws(() => worker.cut(snapshot,borders,4096,{P:cell}));
  }
  const bad = structuredClone(moved.plan.pieces[0]);
  bad.header = JSON.stringify({...JSON.parse(bad.header),covers:null});
  assert.throws(() => worker.work(bad,moved.rows[0]), /manifest/);
  cases.push({...moved,modules});
  // Move the edge job and request exact comparison keys in the same plan.
  const options = {recordPasses:true};
  const tracked = new Pieces(core,schema,bytes,{profile,...options});
  const recorded = check(tracked,rules,snapshot,borders,overrides,options);
  assert.deepEqual(recorded.report.gaps,moved.report.gaps);
  assert.deepEqual(recorded.report.passed.filter(key => key.startsWith("post.load/")), ["post.load/I"]);
  const load = recorded.replies.flatMap(r => r.answers).find(a => a.rule === 3 && a.first === "P");
  assert.equal(load.reason,"outside_coverage");
  assert.deepEqual(load.said.passed,[]);
  cases.push({...recorded,modules});
  tracked.close();
  delete window.net;
  const absentNet = check(worker,rules,JSON.stringify(window),borders);
  assert.ok(absentNet.report.gaps.some(g => g.reason === "missing_table" && g.about === "net"));
  assert.deepEqual(absentNet.report.missing_tables.net, ["net.tested", "post.near"]);
  assert.equal(absentNet.report.missing_tables.slide, undefined);
  cases.push({...absentNet,modules});
  const lone = {crs:"OGC:CRS84",post:[point("P",0)],net:[],
    slide:[part("S1",["P"],0),part("S2",undefined,90000)]};
  const partial = check(worker,rules,JSON.stringify(lone),borders);
  assert.ok(partial.report.gaps.some(g => g.reason === "unknown_incoming" && g.about === "S2"));
  cases.push({...partial,modules});
  const empty=check(worker,rules,JSON.stringify({crs:"OGC:CRS84"}),[[],[]]);
  assert.deepEqual(empty.replies,[]);
  assert.deepEqual(empty.report.missing_tables.chute, ["chute.drops", "chute.ends", "chute.grade", "chute.run"]);
  assert.ok(empty.report.missing_tables.post.includes("post.passage")); // On trial.
  cases.push({...empty, modules});
  for(const rule of rules)rule.close();
  own.close();
  worker.close();
  // Incorrect and absent reach. Keep the bytecode and the length of its section.
  for(const reach of [0,1900000]){
    const body=Buffer.from(bytes[2]);
    const raw=Buffer.from(WebAssembly.Module.customSections(new WebAssembly.Module(body),"rule")[0]);
    const meta=JSON.parse(raw);
    if(reach)meta.rule.reach.count=reach;
    else delete meta.rule.reach;
    const offset=body.indexOf(raw);
    const changed=Buffer.from(JSON.stringify(meta));
    assert.ok(changed.length<=raw.length);
    body.fill(32,offset,offset+raw.length);
    changed.copy(body,offset);
    assert.throws(()=>new Pieces(core,schema,[body]),/reach/);
  }
}

// A compiled rule runs out of steps on only one post. Preserve the stop,
// discard partial findings and keep independent rules.
{
  const modules=["target/post_fills.ts.wasm","target/post_passage.ts.wasm"].map(f=>readFileSync(f));
  const worker=new Pieces(core,schema,modules,{profile});
  const rules=modules.map(b=>new Rule(plain,schema,b,[],{profile}));
  const data=JSON.stringify({crs:"OGC:CRS84",post:[{id:"ok",geometry:[-1,0],age_group:null},{id:"slow",geometry:[1,0],age_group:"toddlers"}],net:[],slide:[]});
  const map=openMap(plain,schema,data);
  const {plan,rows}=worker.cut(data,[[0],[]]);
  const result=worker.join(plan,plan.pieces.map((p,i)=>worker.work(p,rows[i])));
  assert.equal(result.jobs.length,4);
  assert.equal(result.jobs[1].reason,"stopped");
  assert.ok(result.jobs.slice(2).every(a=>a.status==="passed"));
  assert.equal(result.report.stopped.length,1);
  assert.equal(JSON.stringify(result.report),JSON.stringify(report(plain,rules,profile)));
  worker.close();
  for(const rule of rules)rule.close();
  plain.drop_map(map);
}

// One call on P@/% emits three targets. The pass at C/%2F@ becomes a
// gap, then a finding. Compare with a new rule and a new plan at every edit.
// The cases below also go through the native command and Python piece host.
const data = readFileSync("tests/park/three.json", "utf8");
const reviews = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.test_replay"]));
const map = openMap(plain, schema, data);
for (const language of ["py", "rs", "ts"]) {
  const modules = [`target/post_room.${language}.wasm`];
  const bytes = modules.map(file => readFileSync(file));
  const rule = new Rule(plain, schema, bytes[0]);
  const olderCore = { ...plain };
  delete olderCore.judge_passes;
  const olderRule = new Rule(olderCore, schema, bytes[0]);
  assert.equal(JSON.stringify(olderRule.all()), JSON.stringify(rule.all()));
  assert.throws(() => olderRule.all({ recordPasses: true }), /cannot record passing comparisons/);
  olderRule.close();
  rule.remember();
  let calls = 0;
  const one = rule.one.bind(rule);
  rule.one = (...args) => {
    calls++;
    return one(...args);
  };
  let previous;
  for (const { profile, fresh: reference } of reviews) {
    const fresh = compiled(reference, ...bytes);
    rule.lay({ profile });
    assert.deepEqual(report(plain, [rule], profile, [], { recordPasses: true }), fresh);
    assert.equal("passed" in rule.all(), false);
    assert.equal(calls, 2); // P@/% and the distant support Q, just once each
    assert.deepEqual(await judge(schema, data, bytes, { profile, recordPasses: true }), fresh);
    const worker = new Pieces(core, schema, bytes, { profile, recordPasses: true });
    const cuts = [[50000], []];
    const { plan, rows } = worker.cut(data, cuts);
    assert.ok(plan.pieces.length > 1);
    const replies = plan.pieces.map((piece, i) => worker.work(piece, rows[i])).reverse();
    if (previous) assert.throws(() => worker.join(plan, previous), /stale/);
    previous = replies;
    const joined = worker.join(plan, replies);
    assert.deepEqual(joined.report, fresh);
    cases.push({ data, cuts, plan, rows, replies, profile, modules, report: joined.report });
    worker.close();
  }
  rule.close();
}
plain.drop_map(map);

sayMore(plain, core, schema, cases);

async function recording(names, snapshot, passed, tried = [], language = "py", owners = {}) {
  const modules = names.map(name => `target/${name}.${language}.wasm`);
  const bytes = modules.map(file => readFileSync(file));
  const data = JSON.stringify(snapshot);
  const options = { recordPasses: true };
  const report = await judge(schema, data, bytes, options);
  assert.deepEqual(report.passed, passed);
  assert.deepEqual(report.tried.passed, tried);
  const cuts = [[50000], []];
  const worker = new Pieces(core, schema, bytes, options);
  const { plan, rows } = worker.cut(data, cuts, 4096, owners);
  const replies = plan.pieces.map((p, i) => worker.work(p, rows[i])).reverse();
  assert.deepEqual(worker.join(plan, replies).report, report);
  const missing = worker.join(plan, []).report;
  assert.deepEqual(missing.passed, []);
  assert.deepEqual(missing.tried.passed, []);
  const ordinary = new Pieces(core, schema, bytes);
  assert.throws(() => ordinary.work(plan.pieces[0], rows[0]), /rules/);
  assert.throws(() => ordinary.join(plan, replies));
  cases.push({ data, cuts, owners, plan, rows, replies, profile: "", modules, report });
  ordinary.close();
  worker.close();
  return report;
}

// A survey window does not give a permit a position or prevent reading its flag.
for (const language of ["py", "ts", "rs"]) {
  const rows = JSON.parse(readFileSync("tests/park/permits.json", "utf8"));
  rows.covers = { shell: [[100,100],[20000,100],[100,20000]] };
  const owners = { P: [1, 0], S: [0, 0] };
  const result = await recording(["permit_signed"], rows, ["permit.signed/S"], [], language, owners);
  assert.equal(cases.at(-1).plan.pieces.length, 2);
  assert.deepEqual(result.findings.map(f => [f.key, f.measured, f.at, f.no_place]),
    [["permit.signed/P", 1, null, true]]);
  assert.deepEqual(result.gaps.map(g => [g.key, g.reason]), [["permit.signed/U", "missing_value"]]);
}

// The first missing support stops post.clear. The independent pair with
// C survives, even though all three distances round to zero millimetres.
for (const language of ["py", "ts", "rs"]) {
  const line = y => [[-5000, y], [5000, y]];
  const a = { id: "A", geometry: line(0) }, b = { id: "B", geometry: line(0) };
  const rows = {
    crs: "OGC:CRS84", net: [],
    post: [{ id: "P", geometry: [0, 0] }, { id: "Q", geometry: [90000, 0] }],
    slide: [b, a, { id: "C", geometry: line(1), posts: ["Q"] }],
  };
  const read = () => recording(["post_clear", "post_room"], rows, [], [], language);
  for (const frame of [a, b]) {
    const { gaps, findings } = await read();
    const gap = gaps.find(g => g.key === "post.clear/P");
    assert.deepEqual([gap.reason, gap.about], ["missing_link", frame.id]);
    assert.deepEqual(findings.map(f => f.key), ["post.room/P@C"]);
    frame.posts = ["P"];
  }
  const clear = async () => (await read()).findings.find(f => f.key === "post.clear/P");
  const found = await clear();
  assert.deepEqual([found.measured, found.subjects], [0, ["P", "C"]]);
  // Equal distances, opposite pins. A comes first by id even with B drawn first.
  rows.slide = [b, a];
  a.geometry = line(9000);
  b.geometry = line(-9000);
  a.posts = ["Q"];
  delete b.posts;
  const tied = await clear();
  assert.deepEqual(tied.subjects, ["P", "A"]);
  assert.ok(tied.at.lat_ndeg > 0);
}

// Both band edges pass. The third crossing fails. Equal heights at the fourth give no comparison.
for (const language of ["py", "ts", "rs"]) {
  await recording(["chute_band"], {
    crs: "OGC:CRS84",
    chute: [
      { id: "A", staffed: false, geometry: [[0, 0, 4000], [40000, 0, 4000]] },
      { id: "B", geometry: [[10000, -9000, 3000], [10000, 9000, 3000]] },
      { id: "C", geometry: [[20000, -9000, 1000], [20000, 9000, 1000]] },
      { id: "D", geometry: [[30000, -9000, 1100], [30000, 9000, 1100]] },
      { id: "E", geometry: [[35000, -9000, 4000], [35000, 9000, 4000]] },
    ],
  }, ["chute.band/A@B", "chute.band/A@C"], [], language);
  assert.deepEqual(cases.at(-1).report.findings.map(f => f.key), ["chute.band/A@D"]);
}

// Only the passing target remains. Q's empty search adds nothing.
const frames = JSON.parse(data);
frames.slide = frames.slide.slice(2);
await recording(["post_room"], frames, ["post.room/P%40%2F%25@C%2F%252F%40"]);

// P can still see the passing frame, but its search also leaves the survey.
const limited = await recording(["post_room"], {
  ...frames, covers: {shell: [[-1000,-100000],[150000,-100000],[150000,100000],[-1000,100000]]},
}, []);
assert.deepEqual(limited.gaps.map(g => [g.key,g.reason]), [["post.room/P%40%2F%25","outside_coverage"]]);

// A repeated link passes twice. Q carries two slides and passes a trial rule.
await recording(["post_near", "post_passage", "post_room"], {
  crs: "OGC:CRS84", net: [],
  post: [{ id: "P@", geometry: [0, 0] }, { id: "Q", geometry: [100000, 0] }],
  slide: [
    { id: "S/%", geometry: [[0, 0], [10000, 0]], posts: ["P@", "P@"] },
    { id: "A", geometry: [[100000, 0], [110000, 0]], posts: ["Q"] },
    { id: "B", geometry: [[100000, 20000], [110000, 20000]], posts: ["Q"] },
  ],
}, ["post.near/A/Q", "post.near/S%2F%25/P%40", "post.near/S%2F%25/P%40"], ["post.passage/Q"]);

// The old corner switches off N. A bad id gives a schema finding.
await recording(["net_tested"], {
  crs: "OGC:CRS84", units: { net: { tested_with: "kg" } },
  corner: [{ id: "old", part_of: null }],
  net: ["Z", "A", "N", "bad id"].map(id => ({
    id, geometry: [[0, 0], [10000, 0]], age_group: "all", tested_with: 300, corner: id === "N" ? "old" : null,
  })),
}, ["net.tested/A", "net.tested/Z"]);

// A sees X across L. D shares R on the same side and would only appear
// in R.right_of. B's own neighbours matter to sideways but never to first.
for (const lang of ["py", "ts", "rs"]) {
  const modules = ["first", "sideways"].map(name => `target/walk_${name}.${lang}.wasm`).concat(measure);
  const worker = new Pieces(core, schema, modules.map(f => readFileSync(f)), { recordPasses: true });
  const walk = (id, beside = [], left = "L", right = "R") => ({
    id, geometry: [[0,0],[100,0]], pace: 3, beside, left, right, kerb: [left, right],
  });
  const data = JSON.stringify({
    crs: "OGC:CRS84",
    walk: [walk("A", ["B"]), walk("B", ["C"]), walk("C"), walk("D", [], "K", "R"), walk("X", [], "Q", "L")],
    kerb: ["L", "R", "Q", "K"].map(id => ({ id, geometry: [[0,0,null],[100,0,null]] })),
  });
  const cuts = [[], []];
  const { plan, rows } = worker.cut(data, cuts);
  const [piece] = plan.pieces;
  const replies = [worker.work(piece, rows[0])];
  const whole = worker.join(plan, replies);
  const start = jobs => jobs.filter(j => j.first === "A");
  assert.deepEqual(start(whole.jobs).map(j => j.status), ["passed", "findings"]);
  const losses = [];
  for (const [lost, missing] of [
    [["D"], [[], []]],
    [["L"], [[], ["L"]]],
    [["C"], [[], ["C"]]],
    [["B"], [["B"], ["B"]]],
    [["X"], [[], ["X"]]],
    // Losing X on the first step blocks the second step to C.
    [["C", "D", "X"], [[], ["X"]]],
  ]) {
    const left = rows[0].filter(r => !lost.includes(JSON.parse(r)[1].id));
    const receipt = worker.work(piece, left);
    const { jobs, report } = worker.join(plan, [receipt]);
    for (const job of start(jobs)) {
      assert.deepEqual(job.missing, missing[job.rule]);
      if (job.missing.length) {
        assert.equal(job.reason, "missing_rows");
      } else {
        const expected = whole.jobs[job.ordinal];
        assert.equal(job.status, expected.status);
        assert.deepEqual(job.said, expected.said);
      }
    }
    losses.push({ lost, receipt, report });
  }
  const changed = structuredClone(replies);
  delete changed[0].have.X;
  assert.throws(() => worker.join(plan, changed), /changed answer/);
  cases.push({ data, cuts, plan, rows, replies, modules, profile: "", report: whole.report, losses });
  worker.close();
}

const replies=execFileSync("uv",["run","python","tests/pieces.py"],{input:JSON.stringify(cases),encoding:"utf8",maxBuffer:16000000});
const responses = replies.trim().split("\n");
assert.equal(responses.length, cases.length);
for(const [index,line] of responses.entries()){
  const sample=cases[index];
  const reader = new Pieces(core, schema, sample.modules.map(f => readFileSync(f)), {
    profile: sample.profile, recordPasses: "passed" in sample.report,
  });
  assert.equal(JSON.stringify(reader.join(sample.plan,JSON.parse(line)).report),JSON.stringify(sample.report));
  reader.close();
}
console.log("Pieces agree with whole reports in all three languages, native and WebAssembly");
