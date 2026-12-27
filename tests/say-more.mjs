// Check the rule jobs as well as the joined report. The caller sends
// these same plans and receipts through the native and Python hosts.
import { compiled } from "./same.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { Pieces } from "../page/pieces.mjs";
import { Rule, ask, openMap, report } from "../page/rules.mjs";
import { readKey } from "./keys.ts";

const names = ["chute_crossings", "chute_surveys", "post_depth", "frame_posts", "post_pair"];
const cuts = [[0, 15000, 100000, 120000, 2005000], [0]];
const windows = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.test_windows"]));
const snapshots = JSON.parse(execFileSync(".venv/bin/python", ["-m", "tests.test_say_more"]));

export function sayMore(plain, core, schema, cases) {
  function pieces(modules, data, profile, expected, owners = {}) {
    const worker = new Pieces(core, schema, modules.map(file => readFileSync(file)), { profile, recordPasses: "passed" in expected });
    const { plan, rows } = worker.cut(data, cuts, 4096, owners);
    for (const p of plan.pieces) {
      for (const job of p.jobs) {
        if (owners[job.first]) assert.deepEqual(p.owner, owners[job.first]);
        if (["frame.posts", "frame.sheet"].includes(plan.rules[job.rule].id)) assert.deepEqual(job.need, [job.first]);
      }
    }
    const replies = plan.pieces.map((p, i) => worker.work(p, rows[i])).reverse();
    const joined = worker.join(plan, replies);
    assert.equal(JSON.stringify(joined.report), JSON.stringify(expected));
    cases.push({ modules, data, profile, cuts, owners, plan, rows, replies, report: expected });
    worker.close();
    return { ...joined, rows };
  }

  for (const lang of ["py", "ts", "rs"]) {
    // Reuse each map and judge across edits. Recut the corresponding
    // fresh snapshot for every worker, including on header-only edits.
    for (const {names, steps} of windows) {
      const files = names.map(id => `target/${id.replace(".", "_")}.${lang}.wasm`);
      const checks = files.map(path => new Rule(plain, schema, readFileSync(path)));
      for (const check of checks) {
        assert.deepEqual(check.check(), []);
        check.remember();
      }
      const map = openMap(plain, schema, JSON.stringify(steps[0].data));
      for (const [i, {edit, data, expected}] of steps.entries()) {
        if (i) ask(plain, "edit", JSON.stringify(edit));
        const current = () => report(plain, checks, "", [], {recordPasses:true});
        const whole = current();
        assert.deepEqual(whole, compiled(expected, ...files), `${lang} ${names} edit ${i}`);
        assert.deepEqual(current(), whole, "replay after edit");
        // Give the two ends different workers, even when their positions
        // share a cell. Scheduling must not change the owner of the pair.
        const owners = names.includes("post.pair")
          ? Object.fromEntries(data.post.map(p => [p.id, p.id === "A" ? [0, 0] : [1, 1]]))
          : {};
        pieces(files, JSON.stringify(data), "", whole, owners);
      }
      for (const check of checks) check.close();
      plain.drop_map(map);
    }
    const modules = names.map(name => `target/${name}.${lang}.wasm`);
    // Trying a rule on a map also runs it with diagnostic limits. These
    // must respect the same horizon, even when the primary is a minimum.
    const tried = modules.map(file => JSON.parse(execFileSync("target/debug/lox-try", [
      "--json", "target/park.json", "tests/park/say-more.json", file,
    ])));
    assert.match(tried[2].map.fail[0][1], /^at least 3$/);
    assert.equal(tried[4].map.findings, 1);
    assert.equal(tried[2].map.lowest, null);
    assert.equal(tried[4].map.highest, null);
    const rules = modules.map(file => new Rule(plain, schema, readFileSync(file)));
    let calls = 0;
    for (const rule of rules) {
      assert.deepEqual(rule.check(), []);
      rule.remember();
      const once = rule.one.bind(rule);
      rule.one = (...args) => {
        calls++;
        return once(...args);
      };
    }
    let map = openMap(plain, schema, JSON.stringify(snapshots[0].data));
    for (const [i, snapshot] of snapshots.entries()) {
      const { expected, profile } = snapshot;
      const data = JSON.stringify(snapshot.data);
      if (snapshot.fresh) {
        plain.drop_map(map);
        map = openMap(plain, schema, data);
      } else if (i && !profile) ask(plain, "edit", data);
      for (const rule of rules) rule.lay({ profile });
      const before = calls;
      const whole = report(plain, rules, profile, [], { recordPasses: true });
      assert.deepEqual(whole, compiled(expected, ...modules), lang + " after edit " + i);
      if (profile) assert.equal(calls, before, "all five rules replay their measurements");
      const { jobs } = pieces(modules, data, profile, whole);
      if (snapshot.no_corner) {
        const pair = jobs.find(job => job.rule === 0 && job.first === "ride#/@%C");
        assert.equal(pair.status, "no_verdict");
        assert.deepEqual(pair.said.findings.map(f => readKey(f.key)), [
          ["chute.crossings", ["ride#/@%C"], ["ride#/@%B"], "0:10000:0"],
          ["chute.crossings", ["ride#/@%C"], ["ride#/@%B"], "0:30000:0"],
        ]);
        assert.equal(pair.said.gaps[0].about, "ride#/@%A");
      }
      if (!i) {
        const job = (rule, id) => jobs.find(j => j.rule === rule && j.first === id);
        const mixed = job(0, "C");
        assert.equal(mixed.status, "no_verdict");
        assert.equal(mixed.said.findings[0].key, "chute.crossings/C@B#0:20000:0");
        assert.equal(mixed.said.gaps[0].key, "chute.crossings/C@A#0:10000:0");
        assert.deepEqual(job(1, "R#").said.findings.map(f => readKey(f.key)), [
          ["chute.surveys", ["R#"], ["S#%/@"], "0:110000:0"],
          ["chute.surveys", ["R#"], ["S#%/@"], "1:130000:0"],
        ]);
        assert.equal(job(4, "P").status, "findings");
        assert.equal(job(4, "Q").status, "passed");
        assert.equal(job(4, "Q").said, null);
        assert.ok(!whole.passed.some(key => key.startsWith("post.pair/")));
      }
    }
    for (const rule of rules) rule.close();
    plain.drop_map(map);

    // Q exists outside the frame's piece. X was rejected. Z never arrived.
    // Each frame travels alone. The count needs no post rows.
    const data = JSON.stringify({
      crs: "OGC:CRS84",
      net: [],
      post: [{ id: "Q", geometry: [3000000, 0] }, { id: "X", geometry: [0, 91000000000] }],
      slide: [
        { id: "F", geometry: [[0, 0], [1000, 0]], posts: ["Q", "Z", "Q"] },
        { id: "H", geometry: [[0, 0], [1000, 0]], posts: ["Q", "X", "Q"] },
        { id: "J", geometry: [[0, 0], [1000, 0]], posts: [] },
        { id: "G", geometry: [[0, 0], [1000, 0]] },
      ],
    });
    const count = new Rule(plain, schema, readFileSync(modules[3]));
    const only = openMap(plain, schema, data);
    const whole = report(plain, [count]);
    assert.deepEqual(whole.findings.filter(f => f.rule === "frame.posts").map(f => [f.key, f.measured]),
      [["frame.posts/F", 3], ["frame.posts/H", 3]]);
    assert.ok(whole.findings.some(f => f.key === "schema.missing_target/F@posts"));
    assert.deepEqual(whole.gaps.map(g => [g.key, g.reason]), [["frame.posts/G", "missing_link"]]);
    const { rows, jobs } = pieces([modules[3]], data, "", whole);
    assert.equal(jobs.find(j => j.first === "J").status, "passed");
    assert.deepEqual(rows.flat().map(row => JSON.parse(row)[0]), ["slide", "slide", "slide", "slide"]);
    plain.drop_map(only);
    count.close();
  }
}
