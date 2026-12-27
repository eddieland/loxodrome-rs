// When a page runs which rule: with each change, when the hand rests, or when somebody asks. No dependencies.
//
// A rule says its time in the file beside it, `when`. A page measures, and what is too slow for its time goes to the next
// one. For each rule it says which time that is, and whether its answers are of the map as it is now.

import { heard, notThere, together } from "./rules.mjs";

/** The times, the earliest first, and how long all rules of one may take together, in milliseconds. */
const AIMS = { instant: 16, debounced: 300, "on demand": 30_000, batch: Infinity };
const TIMES = Object.keys(AIMS);
/** So long after the last change the hand rests, in milliseconds. */
const REST = 300;
/** Of so many rounds the middle one counts, so that one hiccup moves nothing. */
const ROUNDS = 5;

const middle = (all) => [...all].sort((one, other) => one - other)[Math.floor(all.length / 2)];

export class Rounds {
  /**
   * `rules` are open, with this `profile`, and `refused` is as in `report`. `when` has another time for some rules, by id.
   * `show` is called after a round that the page did not ask for itself. The rest is for tests.
   */
  constructor(core, rules, {
    profile = "", refused = [], when = {}, show = () => {}, hear = (rule) => heard(core, rule), now = () => performance.now(),
    // A browser calls these two only as functions, not as methods of something.
    wait = (what, ms) => setTimeout(what, ms), stop = (timer) => clearTimeout(timer),
  } = {}) {
    Object.assign(this, { core, profile, refused: refused.map(notThere), show, hear, now, wait, stop });
    this.rules = rules.map((rule) => ({ rule, when: when[rule.facts.id] ?? rule.facts.when }));
    const stranger = Object.keys(when).find((id) => !rules.some((rule) => rule.facts.id === id));
    if (stranger !== undefined) throw new Error(`there is no rule ${JSON.stringify(stranger)} here to run at another time`);
    for (const { rule, when: time } of this.rules) {
      if (!TIMES.includes(time)) throw new Error(`${rule.facts.id}: ${JSON.stringify(time)} is no time. There are ${TIMES.join(", ")}`);
    }
    this.opened();
  }

  /** Another map than before: what was measured, moved and said on the last one is of no use. Then call `changed`. */
  opened() {
    this.stop(this.resting);
    this.map = null;
    this.took = Object.fromEntries(TIMES.map((time) => [time, []]));
    for (const one of this.rules) Object.assign(one, { now: one.when, took: [], said: null, isNew: false, moved: [] });
  }

  /** The map that is open now is new, or was edited. Runs what is instant, and what is debounced once nothing changed for a while. */
  changed() {
    this.map = this.core.selected();
    // Nothing would ever renew the answers of what went to the batch.
    for (const one of this.rules) Object.assign(one, { isNew: false, said: one.now === "batch" ? null : one.said });
    this.stop(this.resting);
    this.round("instant");
    this.resting = this.wait(() => {
      this.round("debounced");
      this.show();
    }, REST);
  }

  /** Somebody wants to know: runs all but what is for a batch, if its answers are not of this map. */
  ask() {
    this.stop(this.resting);
    this.round("debounced");
    this.round("on demand");
  }

  /** Do something with the map that `changed` saw, if another one was opened since. Nothing if it is gone. */
  on(what) {
    const { core, map } = this;
    if (map === null) return undefined;
    const before = core.selected();
    try {
      return core.select(map) ? what() : undefined;
    } finally {
      core.select(before);
    }
  }

  round(time) {
    this.on(() => this.run(time));
  }

  run(time) {
    const all = this.rules.filter((one) => one.now === time && !one.isNew);
    if (!all.length) return;
    let sum = 0;
    for (const one of all) {
      const begin = this.now();
      one.said = this.hear(one.rule);
      const took = this.now() - begin;
      one.isNew = true;
      one.took = [...one.took, took].slice(-ROUNDS);
      sum += took;
    }
    this.took[time] = [...this.took[time], sum].slice(-ROUNDS);
    const usual = middle(this.took[time]);
    if (this.took[time].length < ROUNDS || usual <= AIMS[time]) return;
    const dearest = all.reduce((one, other) => (middle(other.took) > middle(one.took) ? other : one));
    const to = TIMES[TIMES.indexOf(time) + 1];
    dearest.moved.push({ from: time, to, ms: middle(dearest.took), all_ms: usual, aim_ms: AIMS[time] });
    dearest.now = to;
    // Both times are other ones from now on.
    this.took[time] = [];
    this.took[to] = [];
  }

  /**
   * The report of `rules.mjs` with the last answers of each rule, and `rules`: for each its time, how long it took in the
   * middle, whether its answers are of the map as it is now, and from where it was moved and why. Call it while that map is
   * there.
   */
  report() {
    const state = ({ now, isNew, said }) =>
      isNew ? "up to date" : now === "batch" ? "not judged here" : said ? "out of date" : "not judged yet";
    const rules = this.rules.map((one) => ({
      rule: one.rule.facts.id, when: one.now, state: state(one), ms: one.took.length ? middle(one.took) : null, moved: one.moved,
    }));
    const all = this.rules.flatMap(({ said }) => (said ? [said] : []));
    const silent = this.rules.map(({ rule }) => rule.facts.id);
    const report = () => {
      const result = together(this.core, [...this.refused, ...all], silent, this.profile);
      for (const { rule } of this.rules) {
        if (rule.build) result.builds[rule.facts.id] = { ...rule.build };
      }
      return result;
    };
    return { ...(this.on(report) ?? report()), rules };
  }
}
