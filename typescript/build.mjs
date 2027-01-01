// `node build.mjs SCHEMA.json FOLDER RULE.ts OUT [RULE.ts OUT …]`: checks each rule and reads it for the compiler.
// `SCHEMA.json` is what `lox-schema layout` prints, `FOLDER` has the schema and its `kinds.ts`, and `RULE.ts` lies below
// it. It writes `OUT.said.json`, for `lox-schema fill`, and `OUT.tree.json`, for `lox-compile`. A rule that it refuses
// leaves no files, and the others go on. How to check types stands in the `tsconfig.json` of the folder that it runs in,
// which need not know the rules.

import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { availableParallelism } from "node:os";
import { join, relative, resolve } from "node:path";
import { Worker } from "node:worker_threads";

import { constants, openAll, places, problems, told } from "./project.mjs";
import { read, Refused } from "./read.mjs";
import { plain } from "./scripts-in-node.mjs";

/** Why a rule has no files, in words for whoever wrote it. */
class Stopped extends Error {}

/** Seconds for the file of a rule, which only says what it is. */
const LONGEST = 10;

const [schema, folder, ...given] = process.argv.slice(2).map((path) => resolve(path));
const layout = JSON.parse(readFileSync(schema, "utf8"));
const kinds = new Map(layout.kinds.map((one) => [one.name, one]));
const rules = given.flatMap((rule, at) => (at % 2 ? [] : [{ rule, out: given[at + 1] }]));

// A project for each, with only this rule and what it imports: another one that is not finished does not matter.
const { projects, close } = openAll(rules.map(({ rule, out }) => {
  writeFileSync(`${out}.tsconfig.json`, JSON.stringify({
    extends: resolve("tsconfig.json"), include: [], files: [rule, join(import.meta.dirname, "core.d.ts")],
  }));
  return `${out}.tsconfig.json`;
}));

process.removeAllListeners("warning");
const sources = new Map();
/** Without its types, which a thread would need most of its time for. */
function source(path) {
  if (!sources.has(path)) sources.set(path, plain(path));
  return [path, sources.get(path)];
}

/** What the rule says about itself. It runs in a thread of its own, so it sees nothing of what another one did. */
async function said(rule, files, program) {
  // Node reads a file by its real path, also behind a link.
  const written = [...files.map((path) => [realpathSync(path), constants(program.getSourceFile(path))]), [realpathSync(join(folder, "kinds.ts")), []]];
  const worker = new Worker(join(import.meta.dirname, "said.mjs"), {
    workerData: { folder, rule, written, sources: [join(import.meta.dirname, "rules.ts"), ...written.map(([path]) => path)].map(source) },
    // What a rule prints is for nobody.
    stdout: true, stderr: true, resourceLimits: { maxOldGenerationSizeMb: 512 },
  });
  const late = setTimeout(() => worker.terminate(), LONGEST * 1000);
  const answer = await new Promise((done) => worker.on("message", done).on("error", done).on("exit", () => done({})));
  clearTimeout(late);
  await worker.terminate();
  if (answer.said) return answer.said;
  if (answer.wrong) throw new Stopped(answer.wrong);
  if (answer instanceof Error && answer.code !== "ERR_WORKER_OUT_OF_MEMORY") throw new Stopped(`${relative("", rule)}: ${answer.message}`);
  throw new Stopped(`${relative("", rule)}: an example takes too much before the rule judges anything, and budgets.toml is not for that. Write out what they need`);
}

async function build({ rule, out }, project) {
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
  if (wrong.length) throw new Stopped(wrong.join("\n"));

  const text = await said(rule, files, program);
  const { schema: digest, labels, rule: { kind, link, limit } } = JSON.parse(text);
  if (digest !== layout.digest) throw new Stopped(`${relative("", folder)}/kinds.ts is printed from another schema than this one: print it again`);
  const held = (one) => one.properties.find(({ name }) => name === link) ?? one.is.map((name) => held(kinds.get(name))).find(Boolean);
  const takes = [kinds.get(kind), ...(link ? [kinds.get(held(kinds.get(kind)).type)] : [])].map((one) => one.class);
  const tree = read({ ...project, layout, folder, rule, takes, isCount: limit.of === null, labels, place: places });
  writeFileSync(`${out}.said.json`, text);
  writeFileSync(`${out}.tree.json`, JSON.stringify(tree));
}

const why = [];
const next = rules.entries();
await Promise.all(Array.from({ length: availableParallelism() }, async () => {
  for (const [at, one] of next) {
    await build(one, projects[at]).catch((wrong) => {
      // Any other is a mistake of ours, and the next rule may still build.
      why[at] = wrong instanceof Refused ? told(wrong.file, wrong.start, wrong.message) : wrong instanceof Stopped ? wrong.message : wrong.stack;
    });
  }
}));
close();
if (why.length) {
  console.error(why.filter(Boolean).join("\n"));
  process.exitCode = 1;
}
