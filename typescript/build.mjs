// `node build.mjs SCHEMA.json FOLDER RULE.ts OUT`: checks a rule and reads it for the compiler. `SCHEMA.json` is what
// `lox-schema layout` prints, `FOLDER` has the schema and its `kinds.ts`, and `RULE.ts` lies below it. It writes
// `OUT.said.json`, for `lox-schema fill`, and `OUT.tree.json`, for `lox-compile`. How to check types stands in the
// `tsconfig.json` of the folder that it runs in, which need not know the rule.

import { spawnSync } from "node:child_process";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { findPackageJSON } from "node:module";
import { join, relative, resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { constants, open, places, problems, told } from "./project.mjs";
import { read, Refused } from "./read.mjs";

/** Seconds for the file of a rule, which only says what it is. */
const LONGEST = 10;

const [schema, folder, rule, out] = process.argv.slice(2).map((path) => resolve(path));
const layout = JSON.parse(readFileSync(schema, "utf8"));

function stop(text) {
  console.error(text);
  process.exit(1);
}

// Only this rule and what it imports: another one that is not finished does not matter.
writeFileSync(`${out}.tsconfig.json`, JSON.stringify({
  extends: resolve("tsconfig.json"), include: [], files: [rule, join(import.meta.dirname, "core.d.ts")],
}));
const project = open(`${out}.tsconfig.json`);
const { program } = project;
const files = [rule];
for (const one of files) {
  for (const { moduleSpecifier } of program.getSourceFile(one).statements) {
    if (!moduleSpecifier?.text.startsWith(".")) continue;
    const path = join(one, "..", moduleSpecifier.text);
    if (!files.includes(path) && path !== join(folder, "kinds.ts") && program.getSourceFile(path)) files.push(path);
  }
}
const wrong = problems(project, files);
if (wrong.length) stop(wrong.join("\n"));

// Node reads a file by its real path, also behind a link.
const constantsOf = [...files.map((path) => [path, constants(program.getSourceFile(path))]), [join(folder, "kinds.ts"), []]];
const { stdout, stderr, status, error, signal } = spawnSync(
  process.execPath, ["--max-old-space-size=512", join(import.meta.dirname, "said.mjs"), folder, rule],
  { input: JSON.stringify(constantsOf.map(([path, places]) => [realpathSync(path), places])), encoding: "utf8", timeout: LONGEST * 1000, maxBuffer: 2 ** 28 },
);
if (error || signal) {
  stop(`${relative("", rule)}: an example takes too much before the rule judges anything, and budgets.toml is not for that. Write out what they need`);
}
if (status) stop(stderr.trim());
const said = JSON.parse(stdout);
if (said.schema !== layout.digest) stop(`${relative("", folder)}/kinds.ts is printed from another schema than this one: print it again`);

const { kind, link, limit } = said.rule;
const kinds = new Map(layout.kinds.map((one) => [one.name, one]));
const held = (one) => one.properties.find(({ name }) => name === link) ?? one.is.map((name) => held(kinds.get(name))).find(Boolean);
const takes = [kinds.get(kind), ...(link ? [kinds.get(held(kinds.get(kind)).type)] : [])].map((one) => one.class);
try {
  const tree = read({ ...project, layout, folder, rule, takes, isCount: limit.of === null, labels: said.labels, place: places });
  writeFileSync(`${out}.said.json`, stdout);
  writeFileSync(`${out}.tree.json`, JSON.stringify(tree));
  // A helper used only by examples need not appear in the compiled tree. The first settings are written above.
  const configs = program.getConfigFileNames().filter((path) => path !== resolve(`${out}.tsconfig.json`));
  // The manifest of a package chooses its settings.
  const sources = [...program.getSourceFileNames(), ...configs, ...configs.map((path) => findPackageJSON(pathToFileURL(path)) ?? path)];
  writeFileSync(`${out}.imports`, JSON.stringify(sources.map((path) => relative("", path)).sort()));
} catch (why) {
  if (!(why instanceof Refused)) throw why;
  stop(told(why.file, why.start, why.message));
}
project.close();
