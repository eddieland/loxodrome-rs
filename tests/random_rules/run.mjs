// From the repository root after make test-random-rules.
// node tests/random_rules/run.mjs [first-seed [count]]
// node tests/random_rules/run.mjs --shrink seed name
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { compare, onParks } from "./compare.mjs";
import { folder } from "./build.mjs";
import { generate, simpler } from "./generate.mjs";
import { recorded } from "./recorded.mjs";

const [first, next, name] = process.argv.slice(2);
if (first === "--recorded") {
  const results = await compare(recorded);
  assert.equal(results.length, recorded.length);
  for (const r of results.filter(r => r.stage)) {
    console.error(`${r.seed}, ${r.stage} ${r.where}\n${r.difference}`);
    process.exitCode = 1;
  }
  if (!process.exitCode) console.log(`${results.length} constructors round a recorded number alike in Python, TypeScript and Rust`);
} else if (first === "--shrink") {
  assert.ok(Number.isSafeInteger(Number(next)) && Number(next) >= 0);
  assert.match(name, /^[a-z][a-z0-9_]*$/);
  await shrink(generate(Number(next)), name);
} else if (first === "--replay") {
  const [result] = await compare([JSON.parse(readFileSync(next))], true);
  if (result.stage) {
    console.error(result.stage, result.where, result.difference);
    process.exitCode = 1;
  }
} else {
  if (first === undefined) {
    child(["--recorded"]);
    for (const file of readdirSync(import.meta.dirname).filter(name => name.endsWith(".case.json")).sort()) {
      console.log(`Replaying ${file}`);
      child(["--replay", join(import.meta.dirname, file)]);
    }
  }
  const seed = Number(first ?? 0), total = Number(next ?? (first ? 1 : 48));
  assert.ok(Number.isInteger(seed) && seed >= 0 && Number.isInteger(total) && total > 0 && seed + total <= 2 ** 32);
  // Release the checker and Node's import cache between batches.
  if (total <= 48) {
    await batch(seed, total);
  } else {
    for (let i = 0; i < total; i += 48) {
      child([seed + i, Math.min(total - i, 48)]);
    }
  }
}

function child(args) {
  const result = spawnSync(process.execPath, [import.meta.filename, ...args], { stdio: "inherit" });
  if (result.status !== 0) process.exit(result.status ?? 1);
}

async function batch(seed, total) {
  const rules = Array.from({ length: total }, (_, j) => generate(seed + j));
  if (seed === 0 && total === 48) checkCoverage(rules);
  const results = await compare(rules);
  assert.equal(results.length, rules.length);
  const refusals = results.filter(r => r.refusal);
  const errors = results.filter(r => r.stage);
  for (const r of refusals) console.log(r.refusal);
  for (const r of errors) {
    const path = `${folder}/failure-${r.seed}.json`;
    writeFileSync(path, JSON.stringify(generate(r.seed), null, 2));
    console.error(`Seed ${r.seed}, ${r.stage} ${r.where}\n${r.difference}\nSaved ${path}`);
    console.error(`node tests/random_rules/run.mjs --shrink ${r.seed} case_${r.seed}`);
  }
  const passed = results.length - errors.length - refusals.length;
  const specified = results.filter(r => ["halves", "division"].includes(r.family)).length;
  console.log(`Seeds ${seed}–${seed + total - 1} • ${passed} Python/TypeScript/Rust comparisons passed ` +
    `(${specified} with language-specific expectations), ${refusals.length} refused, ${errors.length} differences`);
  if (errors.length) process.exitCode = 1;
}

// Keep the guarantees of the short run when adding new productions.
function checkCoverage(rules) {
  const used = new Set();
  for (const r of rules) {
    used.add(r.family);
    for (const step of r.steps) {
      used.add(step.op);
      for (let e = step.expr; e !== "v"; e = e.inner) used.add(e.op);
    }
  }
  for (const op of ["count", "height", "near", "link", "links", "halves", "division", "key", "remainder",
    "pairs", "branch", "loop", "while", "filter", "swap", "fraction", "lookup", "put", "sort", "mod", "floor", "helper", "round"]) {
    assert.ok(used.has(op), `CI seeds no longer cover ${op}`);
  }
  for (const flag of [true, false]) {
    assert.ok(rules.some(r => r.family === "links" && r.extra === flag));
    assert.ok(rules.some(r => r.family === "height" && r.vertex === flag));
  }
}

async function shrink(rule, name) {
  const [failure] = await compare([rule], true);
  assert.ok(failure.stage, "No repeatable difference");
  assert.notEqual(failure.stage, "park witnesses", "Restore the missing branch witness before shrinking");
  const path = `${folder}/${name}.json`;
  const save = () => writeFileSync(path, JSON.stringify(rule, null, 2) + "\n");
  save();
  const same = result => result.stage === failure.stage && result.where === failure.where;
  const tried = new Set();
  let run = await onParks(rule);
  // Repeat until no single deletion or simplification keeps the same failure.
  for (;;) {
    let smaller;
    for (const candidate of smallerParks(rule)) {
      if (same(await run(candidate))) {
        smaller = candidate;
        break;
      }
    }
    if (!smaller) {
      for (const candidate of simpler(rule)) {
        const key = JSON.stringify(candidate);
        if (tried.has(key)) continue;
        tried.add(key);
        const test = await onParks(candidate);
        if (same(await test(candidate))) {
          smaller = candidate;
          run = test;
          break;
        }
      }
    }
    if (!smaller) break;
    rule = smaller;
    save();
  }
  const regression = join(import.meta.dirname, `${name}.case.json`);
  writeFileSync(regression, readFileSync(path), { flag: "wx" });
  console.log(`node tests/random_rules/run.mjs --replay ${regression}`);
}

function* smallerParks(rule) {
  const { park } = rule;
  for (const [kind, rows] of Object.entries(park)) {
    if (!Array.isArray(rows)) continue;
    for (const [i, row] of rows.entries()) {
      yield { ...rule, park: { ...park, [kind]: rows.toSpliced(i, 1) } };
      for (const key of Object.keys(row)) {
        if (key === "id" || key === "geometry") continue;
        if (key === "posts" && row.posts.length > 1) {
          for (let j = 0; j < row.posts.length; j++) {
            const one = { ...row, posts: row.posts.toSpliced(j, 1) };
            yield { ...rule, park: { ...park, [kind]: rows.with(i, one) } };
          }
        }
        const reduced = { ...row };
        delete reduced[key];
        yield { ...rule, park: { ...park, [kind]: rows.with(i, reduced) } };
      }
    }
  }
}
