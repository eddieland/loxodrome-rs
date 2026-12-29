// `node build.mjs SCHEMA.json FOLDER RULE.ts OUT`: checks a rule and reads it for the compiler. `SCHEMA.json` is what
// `lox-schema layout` prints, `FOLDER` has the schema and its `kinds.ts`, and `RULE.ts` lies below it. It writes
// `OUT.said.json`, for `lox-schema fill`, and `OUT.tree.json`, for `lox-compile`. How to check types stands in the
// `tsconfig.json` of the folder that it runs in, which need not know the rule.

import { execFile } from "node:child_process";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { join, relative, resolve } from "node:path";

/** Seconds for the file of a rule, which only says what it is. */
const LONGEST = 10;

const [schema, folder, rule, out] = process.argv.slice(2).map((path) => resolve(path));
const layout = JSON.parse(readFileSync(schema, "utf8"));

// Start Node and its type stripper while the checker starts. The child
// waits on stdin before evaluating any rule or import. Failed checks leave
// it no declaration to run. Neither process survives the build.
const { promise: done, resolve: finish } = Promise.withResolvers();
const child = execFile(
  process.execPath, ["--max-old-space-size=512", join(import.meta.dirname, "said.mjs"), folder, rule],
  { encoding: "utf8", maxBuffer: 2 ** 28 },
  (error, stdout, stderr) => finish({ error, stdout, stderr }),
);
process.on("exit", () => child.kill());
const [{ constants, places, problems, told, withProject }, { read, Refused }] = await Promise.all([
  import("./project.mjs"), import("./read.mjs"),
]);

function stop(text) {
  console.error(text);
  process.exitCode = 1;
}

// Only this rule and what it imports: another one that is not finished does not matter.
writeFileSync(`${out}.tsconfig.json`, JSON.stringify({
  extends: resolve("tsconfig.json"), include: [], files: [rule, join(import.meta.dirname, "core.d.ts")],
}));
try {
  await withProject(`${out}.tsconfig.json`, build);
} finally {
  // A checker exception can leave the declaration waiting on stdin.
  if (child.exitCode === null && !child.signalCode) child.kill();
}

async function build(project) {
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
  if (wrong.length) {
    child.kill();
    await done;
    return stop(wrong.join("\n"));
  }

  // Node reads a file by its real path, also behind a link.
  const constantsOf = [...files.map((path) => [path, constants(program.getSourceFile(path))]), [join(folder, "kinds.ts"), []]];
  // Let execFile report an early exit if the child closes the input pipe.
  child.stdin.on("error", () => child.kill());
  child.stdin.end(JSON.stringify(constantsOf.map(([path, places]) => [realpathSync(path), places])));
  const timeout = setTimeout(() => child.kill(), LONGEST * 1000);
  const { stdout, stderr, error } = await done;
  clearTimeout(timeout);
  if (error && (error.signal || typeof error.code !== "number")) {
    return stop(`${relative("", rule)}: an example takes too much before the rule judges anything, and budgets.toml is not for that. Write out what they need`);
  }
  if (error) return stop(stderr.trim());
  const said = JSON.parse(stdout);
  if (said.schema !== layout.digest) return stop(`${relative("", folder)}/kinds.ts is printed from another schema than this one: print it again`);

  const { kind, link, limit } = said.rule;
  const kinds = new Map(layout.kinds.map((one) => [one.name, one]));
  const held = (one) => one.properties.find(({ name }) => name === link) ?? one.is.map((name) => held(kinds.get(name))).find(Boolean);
  const takes = [kinds.get(kind), ...(link ? [kinds.get(held(kinds.get(kind)).type)] : [])].map((one) => one.class);
  try {
    const tree = read({ ...project, layout, folder, rule, takes, isCount: limit.of === null, labels: said.labels, place: places });
    writeFileSync(`${out}.said.json`, stdout);
    writeFileSync(`${out}.tree.json`, JSON.stringify(tree));
  } catch (why) {
    if (!(why instanceof Refused)) throw why;
    return stop(told(why.file, why.start, why.message));
  }
}
