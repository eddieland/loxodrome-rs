// Batch the type checkers but build separate, ordinary modules. Check every
// source before asking whether either translator supports it.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { constants, open, places, problems, told } from "../../typescript/project.mjs";
import { read, Refused } from "../../typescript/read.mjs";
import { written } from "../../typescript/scripts-in-node.mjs";
import { reference } from "../reference.mjs";
import { examples } from "./examples.mjs";
import { limit, source, title } from "./print.mjs";

export const folder = "target/random_rules/park";
const schema = `${folder}/schema.toml`;
const command = (name, args, options) => execFileSync(name, args, {
  encoding: "utf8", maxBuffer: 16 * 1024 * 1024, ...options,
});
const print = (what, ...args) => command("target/debug/lox-schema", [what, schema, ...args]);
const json = path => JSON.parse(readFileSync(path, "utf8"));

function prepare(r, suffix) {
  const name = `seed${r.seed}${suffix}`, base = `${folder}/rules/${name}`;
  const langs = r.family === "key" ? ["py"] : r.family === "remainder" ? ["ts"] : ["py", "ts", "rs"];
  for (const lang of langs) writeFileSync(`${base}.${lang}`, source(r, lang));
  const extra = r.family === "height" && r.extra
    ? `\n[numbers]\nmax_depth_mm = { value = ${r.offset}, why = "Check the depth too" }\n` : "";
  // These examples add a drawn metre to the height. They test whole millimetres.
  const comparison = r.family === "height"
    ? 'comparison = { max_gap_mm = "rounded"' + (r.extra ? ', max_depth_mm = "rounded"' : "") + ' }' : "";
  const low = -1000000000000;
  const usual = r.family === "height" ? 1000 : limit(r) === "max_gap_mm" ? 800 + 100 * r.threshold : r.threshold;
  const limits = r.family === "height" ? [usual, low] : [low, usual];
  writeFileSync(`${base}.toml`, `severity = "warning"
${limit(r)} = ${limits[0]}
range = [${low}, 1000000000000]
why = "Check the threshold"
${comparison}
${extra}`);
  // Reveal numbers on the passing side too, including negative measurements.
  const profiles = ["", `["random.measure"]\nversion = 1\n${limit(r)} = ${limits[1]}\nwhy = "Vary the threshold"\n`];
  return { r, name, base, langs, profiles, limits, file: resolve(`${base}.ts`) };
}

export function interpret(python) {
  command(".venv/bin/python", ["-B", "-m", "tests.random_rules.oracle"], {
    input: JSON.stringify(python.map(c => [c.base, c.r.park, c.profiles, examples(c.r, "py")])),
  });
}

export async function build(rules, suffix = "") {
  mkdirSync(`${folder}/rules`, { recursive: true });
  copyFileSync("tests/park/schema.toml", schema);
  const layout = JSON.parse(print("layout"));
  for (const [lang, suffix] of [["python", "py"], ["typescript", "ts"], ["rust", "rs"]]) {
    writeFileSync(`${folder}/kinds.${suffix}`, print(lang));
  }
  const cases = rules.map(r => prepare(r, suffix));
  const python = cases.filter(c => c.langs.includes("py"));
  if (python.length) {
    command(".venv/bin/python", ["-m", "mypy", "--config-file=", "--strict", "--explicit-package-bases",
      ...python.map(c => `${c.base}.py`)], { stdio: "inherit" });
    interpret(python);
  }
  const files = cases.filter(c => c.langs.includes("ts")).map(c => c.file);
  const config = `${folder}/tsconfig.json`;
  writeFileSync(config, JSON.stringify({
    extends: resolve("tsconfig.json"), include: [], files: [...files, resolve("typescript/core.d.ts")],
  }));
  const project = open(config);
  try {
    const wrong = problems(project, files);
    assert.equal(wrong.length, 0, wrong.join("\n"));
    const kinds = resolve(`${folder}/kinds.ts`);
    written.set(kinds, []);
    const { DECLARED: declared, LAYOUT: schema } = await import(kinds);
    const { _said } = await import(resolve("typescript/rules.ts"));
    for (const c of cases) {
      if (!c.langs.includes("ts")) continue;
      written.set(c.file, constants(project.program.getSourceFile(c.file)));
      const { default: rule } = await import(c.file);
      const said = _said(rule, { schema, declared, words: {}, text: title });
      said.examples = examples(c.r, "ts");
      const raw = `${c.base}.said.json`;
      writeFileSync(raw, JSON.stringify(said));
      writeFileSync(`${c.base}.ts.json`, print("fill", raw, `${c.base}.toml`));
      const takes = "from" in rule.each ? [rule.each.from.name, rule.each.to().name] : [rule.each.name];
      try {
        const tree = read({ ...project, layout, folder: resolve(folder), rule: c.file, takes,
          isCount: !rule.limit.of, labels: rule.shows, place: places });
        writeFileSync(`${c.base}.tree.json`, JSON.stringify(tree));
      } catch (error) {
        if (!(error instanceof Refused)) throw error;
        c.refusal = told(error.file, error.start, error.message);
      }
    }
  } finally {
    project.close();
  }
  const rust = cases.filter(c => c.langs.includes("rs"));
  if (rust.length) buildRust(rust);
  return { layout, cases };
}

// A compiler crash, a checker failure or a new rejection of a supported
// program must never be recorded as a polite refusal.
export function compile(c, lang) {
  const { base, refusal } = c;
  const wasm = `${base}.${lang}.wasm`;
  if (lang === "rs") return readFileSync(wasm);
  const args = lang === "py" ? [`${base}.py`] : [`${base}.tree.json`, `${folder}/kinds.py`];
  const result = refusal ? null : spawnSync("target/debug/lox-compile", [...args, `${base}.${lang}.json`, wasm], { encoding: "utf8" });
  if (result?.error) throw result.error;
  const message = refusal ?? result.stderr.trim();
  if (c.r.family === "key" || c.r.family === "remainder") {
    const expected = lang === "py" ? /\.py:\d+:\d+: .*`key=`.*Write a loop/ : /\.ts:\d+:\d+: .*write `a - b \* Math\.floor\(a \/ b\)`/;
    assert.ok(refusal || result.status === 2);
    assert.match(message, expected);
    return message;
  }
  assert.equal(result?.status, 0, message || String(result?.error ?? result?.signal));
  return readFileSync(wasm);
}

export function plain(c, lang, core, layout, i) {
  if (lang === "py") return json(`${c.base}.answers.json`)[i];
  return reference(core, layout, json(`${c.base}.ts.json`), c.file, []);
}

// Ask Cargo where the locked dependencies live. Compile the native metadata
// printer once and link each small wasm with the same rules library.
function dependencies(flags) {
  const artifacts = command("cargo", ["build", "--locked", "-q", "-p", "loxodrome-rules", "--message-format=json", ...flags])
    .trim().split("\n").map(line => JSON.parse(line)).flatMap(item => item.filenames ?? []).filter(f => /\.(rlib|rmeta)$/.test(f));
  const libs = artifacts.filter(f => /\/libloxodrome_rules[-.]/.test(f));
  assert.ok(libs.length);
  return ["--edition=2024", ...libs.flatMap(lib => ["--extern", `loxodrome_rules=${lib}`]),
    ...[...new Set(artifacts.map(dirname))].map(path => `-Ldependency=${path}`)];
}

let native, wasm;
function buildRust(cases) {
  const target = "wasm32-unknown-unknown";
  native ??= dependencies([]);
  wasm ??= dependencies(["--target", target, "--profile", "rule"]);
  const crate = `${folder}/generated.rs`, says = `${folder}/says`;
  const modules = names => `pub mod kinds;\npub mod rules { loxodrome_rules::rules!(${names.join(", ")}); }\n`;
  writeFileSync(crate, modules(cases.map(c => c.name)) + "fn main() -> std::process::ExitCode { loxodrome_rules::say(&rules::all()) }\n");
  command("rustc", [...native, crate, "-o", says]);
  for (const { base, name, r } of cases) {
    writeFileSync(crate, modules([name]));
    writeFileSync(`${base}.rs.json`, JSON.stringify({ ...JSON.parse(command(says, [name])), examples: examples(r, "rs") }));
    command("rustc", [...wasm, "--target", target, "--crate-type=cdylib", "-Cpanic=abort", "-Copt-level=s",
      "-Coverflow-checks=yes", crate, "-o", `${folder}/raw.wasm`], { env: { ...process.env, RULE: name } });
    print("finish", `${base}.rs.json`, `${base}.toml`, `${folder}/raw.wasm`, `${base}.rs.wasm`);
  }
}
