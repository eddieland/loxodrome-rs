// When a page runs which rule, and what it does with one that is too slow. A clock of its own, and rules that only take
// time. `node tests/when.mjs`, from the folder above.

import "./engine.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { loadCore } from "../page/core.mjs";
import { Rounds } from "../page/when.mjs";
import { openMap, Rule } from "../page/rules.mjs";

const core = await loadCore(readFileSync("page/engine.wasm"));
openMap(core, readFileSync("page/schema.json", "utf8"), readFileSync("example/data/playground.json", "utf8"));

/** Rules that take so many milliseconds, by id, and a clock that only they move, or `rest`. */
function page(rules, more = {}) {
  let [time, map, due] = [0, 0, null];
  const all = Object.entries(rules).map(([id, [when, ms]]) => ({ facts: { id, when, trial: false }, ms }));
  const hear = ({ facts: { id, trial }, ms }) => {
    time += ms;
    const finding = { key: `${id}/A`, rule: id, on: map };
    return { id, trial, said: { findings: [finding], gaps: [], not_in_data: {} }, notes: [] };
  };
  let shown = 0;
  const rounds = new Rounds(core, all, {
    hear, now: () => time, wait: (what, ms) => (due = [what, ms]), stop: () => (due = null), show: () => (shown += 1), ...more,
  });
  return {
    rounds,
    edit: () => ((map += 1), rounds.changed()),
    rest: () => {
      const [what, ms] = due;
      due = null;
      assert.equal(ms, 300);
      what();
    },
    shown: () => shown,
    // Each rule: its time, its state, and of which map its answer is.
    now: () => {
      const { rules, findings } = rounds.report();
      return Object.fromEntries(rules.map(({ rule, when, state }) => [rule, [when, state, findings.find((one) => one.rule === rule)?.on ?? null]]));
    },
    moved: (id) => rounds.report().rules.find(({ rule }) => rule === id).moved,
  };
}

// Each at its time, and nothing looks newer than it is.
{
  const it = page({ a: ["instant", 1], b: ["debounced", 20], c: ["on demand", 900], d: ["batch", 1e6] });
  it.edit();
  const [last, never] = [["on demand", "not judged yet", null], ["batch", "not judged here", null]];
  assert.deepEqual(it.now(), { a: ["instant", "up to date", 1], b: ["debounced", "not judged yet", null], c: last, d: never });
  it.edit();
  it.rest();
  assert.equal(it.shown(), 1);
  assert.deepEqual(it.now(), { a: ["instant", "up to date", 2], b: ["debounced", "up to date", 2], c: last, d: never });
  it.edit();
  it.rounds.ask();
  assert.deepEqual(it.now(), { a: ["instant", "up to date", 3], b: ["debounced", "up to date", 3], c: ["on demand", "up to date", 3], d: never });
  it.edit();
  assert.deepEqual(it.now(), { a: ["instant", "up to date", 4], b: ["debounced", "out of date", 3], c: ["on demand", "out of date", 3], d: never });
}

// The dearest one of a time that takes too long together goes on, once five rounds say so, and only as far as it has to.
{
  const it = page({ a: ["instant", 7], b: ["instant", 9], c: ["instant", 2] });
  for (let at = 0; at < 4; at += 1) it.edit();
  assert.deepEqual(it.moved("b"), []);
  it.edit();
  assert.deepEqual(it.moved("b"), [{ from: "instant", to: "debounced", ms: 9, all_ms: 18, aim_ms: 16 }]);
  // It ran in that round.
  assert.deepEqual(it.now().b, ["debounced", "up to date", 5]);
  for (let at = 0; at < 9; at += 1) it.edit();
  assert.deepEqual(it.now(), { a: ["instant", "up to date", 14], b: ["debounced", "out of date", 5], c: ["instant", "up to date", 14] });
  it.rest();
  assert.deepEqual(it.now().b, ["debounced", "up to date", 14]);
  // On another map it has another chance.
  it.rounds.opened();
  it.edit();
  assert.deepEqual([it.now().b, it.moved("b")], [["instant", "up to date", 15], []]);
}

// One hiccup moves nothing. One that is too slow for a page ends in the batch, and its last answer does not stay.
{
  const slow = page({ a: ["instant", 1] });
  const [one] = slow.rounds.rules;
  for (const ms of [1, 1, 500, 1, 400, 1, 1]) {
    one.rule.ms = ms;
    slow.edit();
  }
  assert.deepEqual(slow.moved("a"), []);
  one.rule.ms = 40_000;
  for (let at = 0; at < 3; at += 1) slow.edit();
  for (let at = 0; at < 5; at += 1) (slow.edit(), slow.rest());
  for (let at = 0; at < 5; at += 1) (slow.edit(), slow.rounds.ask());
  assert.deepEqual(slow.moved("a").map(({ to }) => to), ["debounced", "on demand", "batch"]);
  // Somebody waited for this one.
  assert.deepEqual(slow.now().a, ["batch", "up to date", 20]);
  slow.edit();
  assert.deepEqual(slow.now().a, ["batch", "not judged here", null]);
}

// A page can set another time, for a rule that is there, and no time that there is not.
assert.deepEqual(page({ a: ["instant", 1] }, { when: { a: "on demand" } }).now().a, ["on demand", "not judged yet", null]);
assert.throws(() => page({ a: ["instant", 1] }, { when: { a: "later" } }), /a: "later" is no time. There are instant, debounced/);
assert.throws(() => page({ a: ["instant", 1] }, { when: { b: "batch" } }), /no rule "b" here/);

// With a rule and maps of its own: another map that somebody opens is not judged in place of this one.
{
  const schema = readFileSync("page/schema.json", "utf8");
  const rows = JSON.parse(readFileSync("example/data/playground.json", "utf8"));
  const rule = new Rule(core, schema, readFileSync("page/swing_room.py.wasm"));
  const map = openMap(core, schema, JSON.stringify(rows));
  let rest = () => {};
  const rounds = new Rounds(core, [rule], { when: { "swing.room": "debounced" }, wait: (what) => (rest = what), stop: () => {} });
  const measured = () => rounds.report().findings.map((one) => one.measured);
  rounds.changed();
  const other = openMap(core, schema, JSON.stringify({crs:"OGC:CRS84"}));
  rest();
  assert.deepEqual([core.selected(), measured().length], [other, 1]);
  assert.equal(rounds.report().missing_tables, undefined);
  core.drop_map(map);
  rounds.opened();
  core.select(other);
  rounds.changed();
  rest();
  assert.deepEqual(rounds.report().missing_tables, { swing: ["swing.room"] });
  rounds.changed();
  core.drop_map(other);
  rest();
  assert.equal(rounds.rules[0].isNew, false);
}
console.log("each rule runs at its time, and a slow one is moved and says so");
