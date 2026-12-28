// Compile the three spellings once per program, then run many different maps.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { buildModules, compile } from "../random_rules/build.mjs";
import { settings, source, title } from "./print.mjs";

export const folder = process.env.LOX_TEST_OUTPUT ?? "target/everywhere/park";
export const langs = ["py", "ts", "rs"];
export const json = file => JSON.parse(readFileSync(file, "utf8"));

function prepare({ r, maps }, suffix, built) {
  const name = `seed${r.seed}${suffix}`, base = `${folder}/rules/${name}`;
  const limit = r.family === "units" ? "max_depth_mm" : "max_count";
  const profiles = ["", `["park.check"]\nversion = 1\n${limit} = -1000000000000\nwhy = "See every reading"\n`];
  for (const lang of [...langs, "toml"]) {
    const text = lang === "toml" ? settings(r) : source(r, lang, folder.replaceAll("/", ".") + ".kinds");
    const file = `${base}.${lang}`;
    if (built) assert.equal(readFileSync(file, "utf8"), text, "Stale source");
    else writeFileSync(file, text);
  }
  return { r, name, base, langs, maps, profiles, file: resolve(`${base}.ts`) };
}

export function interpret(cases) {
  execFileSync(".venv/bin/python", ["-B", "-m", "tests.everywhere.source"], {
    input: JSON.stringify(cases.map(c => [c.base, c.maps, c.profiles])),
  });
}

export async function build(programs, { built = false, suffix = "" } = {}) {
  const write = program => prepare(program, suffix, built);
  const schema = `${folder}/layout.json`;
  const result = built
    ? { cases: programs.map(write), layout: json(schema) }
    : await buildModules(folder, programs, write, { title, examples: () => [], interpret });
  if (built) interpret(result.cases);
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
