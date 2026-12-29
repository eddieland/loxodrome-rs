// Compile the three spellings once per program, then run many different maps.
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { readFileSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pipeline } from "node:stream/promises";
import { promisify } from "node:util";
import { buildModules, compile } from "../random_rules/build.mjs";
import { plan } from "./examples.mjs";
import { settings, source, title } from "./print.mjs";

export const folder = process.env.LOX_TEST_OUTPUT ?? "target/everywhere/park";
export const langs = ["py", "ts", "rs"];
export const json = file => JSON.parse(readFileSync(file, "utf8"));

function prepare({ r, maps, fixed }, suffix, built, examples) {
  const name = `seed${r.seed}${fixed ? "_fixed" : suffix}`, base = `${folder}/rules/${name}`;
  const limit = r.family === "units" ? "max_depth_mm" : "max_count";
  // The example must always produce a finding, even for a constant rule.
  // Override that low limit with the generated one for the first comparison.
  const profiles = [`["park.check"]\nversion = 1\n${limit} = ${r.limit}\nwhy = "Check the threshold"\n`, ""];
  for (const lang of [...langs, "toml"]) {
    const text = lang === "toml" ? settings({ ...r, limit: -(10 ** 12) }) : source(r, lang, folder.replaceAll("/", ".") + ".kinds");
    const file = `${base}.${lang}`;
    if (built) assert.equal(readFileSync(file, "utf8"), text, "Stale source");
    else writeFileSync(file, text);
  }
  const bundled = examples(r);
  // A mutant has to change a judgement. Never credit a failed example.
  const check = !built && !(r.family === "precision" && !r.fromPosts);
  if (check) assert.ok(bundled.length, "Expected a failing example");
  return { r, name, base, langs, maps, profiles, file: resolve(`${base}.ts`), bundled, check };
}

export async function interpret(cases) {
  // Even a successful exit must supply fresh answers and declarations.
  for (const { base } of cases) {
    rmSync(base + ".py.json", { force: true });
    rmSync(base + ".answers.json", { force: true });
  }
  const input = JSON.stringify(cases.map(c => [c.base, c.maps, c.profiles]));
  const work = promisify(execFile)(".venv/bin/python", ["-B", "-m", "tests.everywhere.source"]);
  await Promise.all([work, pipeline([input], work.child.stdin)]);
  for (const c of cases) {
    const file = c.base + ".py.json";
    writeFileSync(file, JSON.stringify({ ...json(file), examples: c.bundled }));
  }
}

export async function build(programs, { built = false, suffix = "" } = {}) {
  const examples = plan(programs.map(p => p.r));
  const write = program => prepare(program, suffix, built, examples);
  const schema = `${folder}/layout.json`;
  const result = built
    ? { cases: programs.map(write), layout: json(schema) }
    : await buildModules(folder, programs, write, { title, examples, interpret });
  if (built) await interpret(result.cases);
  else writeFileSync(schema, JSON.stringify(result.layout));
  for (const c of result.cases) {
    for (const lang of langs) {
      try {
        compile(c, lang, folder, process.env.LOX_TEST_COMPILER);
      } catch (error) {
        c.error = `${lang} compile: ${error.message}`;
        c.refused = Boolean(c.refusal || error.actual === 2);
        break;
      }
    }
  }
  return result;
}
