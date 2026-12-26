// Says where a rule spends its time in a page, with the names that `make profile` uses in its JSON. No dependencies.
//
// A page has the clock that the browser gives it, which is coarse, and no functions: those are in the browser's own tools,
// where each look here has a mark. Build the module with lines, and its functions have names there.

import { Rule } from "./rules.mjs";

/** What there is time for in one picture, at 60 of them in a second. */
export const FRAME_MS = 1000 / 60;
// So long a time has to be before the clock says enough about it.
const ENOUGH_MS = 20;
const LISTED = 10;
// So many of the slowest are timed again, each for itself.
const AGAIN = 3 * LISTED;
// And so many of all.
const SOME = 31;

/** The smallest step of the clock. In a browser it can be 0.1 ms, longer than most things take. */
function clockStep() {
  let least = Infinity;
  for (let some = 0; some < 10; some += 1) {
    const from = performance.now();
    let to = from;
    while (to === from) to = performance.now();
    least = Math.min(least, to - from);
  }
  return least;
}

/** A rule that keeps how long each judgement took. What it says of the map is to be thrown away. */
class Timed extends Rule {
  start() {
    super.start();
    this.isNew = true;
  }

  /** How long one judgement takes. */
  clock(first, second) {
    const begin = performance.now();
    super.one(first, second);
    return performance.now() - begin;
  }

  one(first, second) {
    // The first one can also do what the rule needs once for each map. So it comes twice.
    const both = this.isNew ? this.clock(first, second) : 0;
    const ms = this.clock(first, second);
    if (this.isNew) this.start_ms += Math.max(0, both - ms);
    this.isNew = false;
    const key = `${first} ${second}`;
    const known = this.times.get(key);
    if (known) {
      known.ms += ms;
      known.longest = Math.max(known.longest, ms);
    } else this.times.set(key, { first, second, ms, longest: ms });
  }

  /** How long this one takes, from so many times that they last `enough`. */
  alone({ first, second }, enough) {
    const { core, number } = this;
    const count = core.judge_begin(number, first);
    let at = 0;
    while (at < count && core.judge_at(number, first, at) !== second) at += 1;
    const run = (some, judge) => {
      const from = performance.now();
      for (let done = 0; done < some; done += 1) {
        core.judge_begin(number, first);
        core.judge_at(number, first, at);
        if (judge) super.one(first, second);
      }
      return performance.now() - from;
    };
    for (let some = 1; ; some *= 2) {
      const ms = run(some, true);
      core.call("judge_said", "", number);
      if (ms < enough) continue;
      // A cold projection can make the first batch much slower. The
      // shortest batch must itself span enough clock ticks to measure.
      const shortest = Math.min(ms, run(some, true), run(some, true));
      core.call("judge_said", "", number);
      if (shortest < enough) continue;
      return Math.max(0, shortest - run(some, false)) / some;
    }
  }
}

/** A core that counts what a rule asks. Only its words are other functions: they are what a module is linked to. */
function counting(core) {
  const calls = {};
  const words = JSON.parse(core.call("words", "", 0))[1];
  const counted = words.map((name) => [name, (...given) => {
    calls[name] = (calls[name] ?? 0) + 1;
    return core[name](...given);
  }]);
  return { core: { ...core, ...Object.fromEntries(counted) }, calls };
}

const round = (value) => Number(value.toPrecision(4));

/**
 * Judge the open map again and again. Gives how long the rule takes for all of it and for each thing, what it asks the
 * engine, and how much of it fits into a frame. Of `measures` it takes those that it calls.
 */
export function profile(core, schema, bytes, measures = [], { frame_ms = FRAME_MS } = {}) {
  const marks = (name, what) => {
    const from = performance.now();
    const given = what();
    performance.measure(`${rule.facts.id}: ${name}`, { start: from, end: performance.now() });
    return given;
  };
  const begin = performance.now();
  const rule = new Timed(core, schema, bytes, measures);
  const ready = performance.now() - begin;
  try {
    // Whole maps, without a clock in between.
    const plain = new Rule(core, schema, bytes, measures);
    const runs = [];
    try {
      plain.all();
      marks("the whole map", () => {
        const until = performance.now() + 5 * ENOUGH_MS;
        let some = 1;
        do {
          const from = performance.now();
          for (let at = 0; at < some; at += 1) plain.all();
          const ms = performance.now() - from;
          if (ms < ENOUGH_MS / 4) some *= 2;
          else runs.push(ms / some);
        } while (runs.length < 3 || performance.now() < until);
      });
    } finally {
      plain.close();
    }
    runs.sort((one, other) => one - other);
    const ms = runs[runs.length >> 1];

    // Each thing. One time is too short for the clock, and the sum of many is not.
    rule.times = new Map();
    rule.start_ms = 0;
    let rounds = 0;
    marks("each thing", () => {
      const until = performance.now() + 5 * ENOUGH_MS;
      do {
        rule.start();
        rule.everything(rounds % 2 === 1);
        core.call("judge_said", "", rule.number);
        rounds += 1;
      } while (rounds < 4 || performance.now() < until);
    });
    // A clock with long steps says 0 mostly, and a whole step now and then: only all of it together is right. So the
    // longest time of a thing is left out only if the browser did something else in it.
    const step = clockStep();
    const usual = ({ longest, ...one }) => {
      const others = (one.ms - longest) / (rounds - 1);
      return { ...one, ms: longest > 10 * others + 5 * step ? others : one.ms / rounds };
    };
    const slowerFirst = (one, other) => other.ms - one.ms;
    const each = [...rule.times.values()].map(usual).sort(slowerFirst);
    const enough = Math.max(2, 20 * step);
    // Which is the middle one, a clock with long steps cannot say. So some of all sizes are timed.
    const some = each.filter((_, at) => at % Math.ceil(each.length / SOME) === 0).map((one) => rule.alone(one, enough));
    const middle = some.sort((one, other) => one - other)[some.length >> 1] ?? 0;
    const slowest = each.slice(0, AGAIN);
    for (const one of slowest) one.ms = rule.alone(one, enough);
    slowest.sort(slowerFirst);
    each.sort(slowerFirst);
    const id = (thing) => JSON.parse(core.call("id_of", "", thing))[1];
    const all = each.reduce((sum, one) => sum + one.ms, 0);
    // From the slowest on: how many of them there is time for, whichever they are.
    let sum = rule.start_ms / rounds;
    const fits = each.findIndex((one) => (sum += one.ms) > frame_ms);

    const { core: other, calls } = counting(core);
    const counted = new Rule(other, schema, bytes, measures);
    try {
      for (const name of Object.keys(calls)) delete calls[name];
      counted.all();
    } finally {
      counted.close();
    }
    const words = Object.entries(calls).map(([word, count]) => ({ word, calls: count, each: round(count / Math.max(1, each.length)) }));
    return {
      id: rule.facts.id,
      ms: round(ms),
      noise: round((runs[Math.floor(runs.length * 0.75)] - runs[runs.length >> 2]) / ms),
      ready_ms: round(ready),
      start_ms: round(rule.start_ms / rounds),
      clock_ms: round(step),
      judged: each.length,
      frame_ms: round(frame_ms),
      whole_map_in_a_frame: ms <= frame_ms,
      any_things_in_a_frame: fits < 0 ? each.length : fits,
      too_slow_for_a_frame: each.filter((one) => one.ms > frame_ms).length,
      words: words.sort((one, other) => other.calls - one.calls),
      each: {
        us: { half: round(middle * 1000), worst: round((slowest[0]?.ms ?? 0) * 1000) },
        worst: slowest.slice(0, LISTED).map((one) => ({ ids: [one.first, one.second].filter((thing) => thing >= 0).map(id), us: round(one.ms * 1000), share: round(one.ms / (all || 1)) })),
      },
    };
  } finally {
    rule.close();
  }
}
