import "../pieces-engine.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { loadCore } from "../../page/core.mjs";
import { openMap, report, Rule } from "../../page/rules.mjs";
import { Pieces } from "../../page/pieces.mjs";
import { build, compile, interpret, plain } from "./build.mjs";
import { compiled } from "../same.mjs";
import { count } from "./examples.mjs";
import { side, sizes } from "./recorded.mjs";

export async function compare(rules, reducing = false) {
  return check(await build(rules), reducing);
}

// Reuse the compiled programs when shrinking just the rows. Each run opens
// fresh hosts and evaluates the Python function on the new park.
let attempt = 0;
export async function onParks(rule) {
  // Node caches imports by path. Give each smaller source a fresh name.
  const built = await build([rule], `_try${attempt++}`);
  const [c] = built.cases;
  return async candidate => {
    c.r = candidate;
    if (c.langs.includes("py")) interpret([c]);
    const [result] = await check(built, true);
    return result;
  };
}

async function check({ layout, cases }, reducing) {
  const schema = JSON.stringify(layout);
  const core = await loadCore(readFileSync("page/engine.wasm"));
  const pieces = await loadCore(readFileSync("page/pieces.wasm"));
  const results = [];
  for (const c of cases) {
    const { r } = c;
    const rows = JSON.stringify(r.park);
    const map = openMap(core, schema, rows);
    const answers = [];
    let stage;
    try {
      for (const lang of c.langs) {
        stage = `${lang} compile`;
        const bytes = compile(c, lang);
        if (typeof bytes === "string") {
          results.push({ seed: r.seed, refusal: bytes });
          continue;
        }
        for (const [i, profile] of c.profiles.entries()) {
          stage = `${lang} whole ${i}`;
          const rule = new Rule(core, schema, bytes, [], { profile });
          const whole = run(core, rule, profile);
          if (lang !== "rs") {
            stage = `${lang} source ${i}`;
            const by = await plain(c, lang, core, layout, i);
            if (lang === "ts" && profile) by.lay({ profile });
            const expected = lang === "py" ? by : run(core, by, profile);
            assert.deepEqual(whole, compiled(expected, bytes));
          }
          if (lang === "py") {
            answers.push(whole);
            stage = "park witnesses";
            if (!reducing && i === (["height", "recorded"].includes(r.family) ? 1 : 0)) witnesses(r, whole);
          }
          stage = `${lang} shared ${i}`;
          if (r.family === "halves" || r.family === "division") {
            assert.deepEqual(whole, compiled(languageAnswer(c, answers[0], lang, i), bytes));
          } else if (lang !== "py") {
            assert.deepEqual(whole, compiled(answers[i], bytes));
          }
          stage = `${lang} pieces ${i}`;
          const worker = new Pieces(pieces, schema, [bytes], { profile, recordPasses: true });
          try {
            const { plan, rows: parts } = worker.cut(rows, r.cuts);
            if (!reducing) assert.ok(plan.pieces.length > 1);
            const replies = plan.pieces.map((piece, i) => worker.work(piece, parts[i]));
            assert.deepEqual(worker.join(plan, replies.reverse()).report, whole);
          } finally {
            worker.close();
          }
        }
      }
      if (answers.length) results.push({ seed: r.seed, family: r.family });
    } catch (error) {
      const where = error instanceof assert.AssertionError ? differingField(error.actual, error.expected) : error.name;
      results.push({ seed: r.seed, stage, where, difference: error.message });
    } finally {
      core.drop_map(map);
    }
  }
  return results;
}

// Keep the failing field during reduction, even if rows change position.
function differingField(actual, expected) {
  if (actual && expected && typeof actual === "object" && typeof expected === "object") {
    const keys = new Set([...Object.keys(actual), ...Object.keys(expected)]);
    for (const key of keys) {
      if (!isDeepStrictEqual(actual[key], expected[key])) {
        const field = Array.isArray(actual) ? "[]" : "." + key;
        return field + differingField(actual[key], expected[key]);
      }
    }
  }
  return "";
}

function run(core, rule, profile) {
  try {
    const result = report(core, [rule], profile, [], { recordPasses: true });
    assert.deepEqual(result.stopped, []);
    assert.deepEqual(result.tried.stopped, []);
    return result;
  } finally {
    rule.close();
  }
}

// Start with every subject, even those that pass at the normal threshold.
// Change only the specified arithmetic and its downstream comparison.
function languageAnswer(c, all, lang, i) {
  const expected = structuredClone(all);
  expected.findings = expected.findings.filter(f => {
    if (f.rule !== "random.measure") return true;
    const row = c.r.park.slide.find(row => row.id === f.subjects[0]);
    f.measured = count(c.r, lang, row.posts.length);
    f.limit.value = c.limits[i];
    if (f.measured > f.limit.value) return true;
    expected.passed.push(f.key);
    return false;
  });
  expected.passed.sort();
  return expected;
}

// Guard against a vacuous match if a map no longer reaches the generated code.
function witnesses(r, { findings, gaps }) {
  const found = findings.filter(f => f.rule === "random.measure");
  const seen = id => found.some(f => f.subjects[0] === id);
  const gap = (id, why) => gaps.some(g => g.subjects[0] === id && g.reason === why);
  assert.ok(found.length && found.every(f => f.at && f.shown.other));
  switch (r.family) {
    case "near":
      assert.deepEqual(found.map(f => f.subjects), [["P@/%", "A"], ["P@/%", "B@"]]);
      assert.ok(gap("Q", "missing_link"));
      break;
    case "link":
      for (const id of ["P@/%", "Q"]) assert.ok(found.some(f => f.subjects[1] === id));
      assert.ok(gap("s4", "missing_value"));
      break;
    case "links":
      assert.ok(seen("null") && seen("s1") && seen("four") && gap("late", "missing_value"));
      assert.equal(gap("s4", "missing_value"), r.extra);
      assert.equal(seen("s4"), !r.extra);
      break;
    case "height":
      assert.ok(seen("wet") && seen("dry"));
      assert.ok(gap("flag", "missing_value"));
      assert.ok(r.vertex ? seen("unsurveyed") : gap("unsurveyed", "missing_height"));
      assert.equal(gap("bare", "cannot_measure"), r.guard === "gap");
      break;
    case "recorded":
      // Not only the same in each language, but the side on which the number is.
      for (const [id, size] of sizes(r)) {
        const f = found.find(f => f.subjects[0] === id);
        if (size === undefined) assert.ok(gap(id, "missing_value"));
        else if (r.gap) assert.equal(Math.sign(f.measured - 5 * r.gap), side(size, r.factor), id);
        else assert.equal(f.measured, side(size, r.factor), id);
      }
      break;
    default:
      for (const n of [1, 2, 3, 4]) {
        const f = found.find(f => f.subjects[0] === `s${n}`);
        assert.equal(f?.measured, count(r, "py", n));
      }
      assert.ok(gap("unlinked", "missing_link"));
      if (r.family === "count") {
        assert.equal(seen("null"), r.guard === "none");
        assert.equal(gap("null", "cannot_measure"), r.guard === "gap");
        assert.equal(gap("unknown", "missing_value"), r.guard !== "none");
      }
  }
}
