// A compiled rule in TypeScript says what Node says of the same lines, and what a compiled rule has not got is refused
// where it stands. `node tests/typescript.mjs [WORD [FILE]]`, from the folder above: only the snippets with this word in them, or
// those of another file.

import "./root.mjs";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

import { loadCore } from "../page/core.mjs";
import { Measures, openMap, Rule } from "../page/rules.mjs";
import { constants, open, places, problems } from "../typescript/project.mjs";
import { read, Refused } from "../typescript/read.mjs";
import { toldOf, written } from "../typescript/scripts-in-node.mjs";
import { MEASURES } from "./measured.mjs";
import { reference } from "./reference.mjs";
import { same } from "./same.mjs";

const TOOLS = process.env.TOOLS ?? "target/debug";
const SCHEMA = "tests/park/schema.toml";
const FOLDER = resolve("target/snippets");
const [word = "", more = "tests/snippets.mjs"] = process.argv.slice(2);
const { MAP, REFUSED, SAME } = await import(resolve(more));
const wrong = [];

const tool = (name, ...given) => execFileSync(`${TOOLS}/${name}`, given, { encoding: "utf8" });
rmSync(FOLDER, { recursive: true, force: true });
mkdirSync(`${FOLDER}/rules`, { recursive: true });
const layout = JSON.parse(tool("lox-schema", "layout", SCHEMA));
writeFileSync(`${FOLDER}/kinds.ts`, tool("lox-schema", "typescript", SCHEMA));
writeFileSync(`${FOLDER}/kinds.py`, tool("lox-schema", "python", SCHEMA));
writeFileSync(`${FOLDER}/tsconfig.json`, JSON.stringify({
  extends: "../../tsconfig.json", compilerOptions: { paths: { "loxodrome/rules": ["../../typescript/rules.ts"] } }, exclude: [],
  include: [".", "../../typescript/core.d.ts"],
}));

const LOX = ["inOrder", "reachable", "Length", "emit", "atMost", "lineThrough", "nearestGap", "pairedGap", "heightAbove", "heights", "incoming", "logarithm", "meters", "mm", "near", "nearIfCovered", "noVerdictOn", "rule", "squareRoot"];
const KINDS = [...readFileSync(`${FOLDER}/kinds.ts`, "utf8").matchAll(/^export (?:class|const|function) ([A-Za-z]\w*)/gm)].map(([, name]) => name);
const all = [...SAME, ...REFUSED].filter(({ body, top }) => `${top}${body}`.includes(word)).map((one, at) => {
  const { kind, body, top, limit } = one;
  const isNear = body.includes("near(") || body.includes("nearIfCovered(");
  const code = `const it = 0; ${top}\n${body}`;
  const uses = (names, more) => names.filter((name) => more.includes(name) || new RegExp(String.raw`(?<![.\w"])${name}\b(?!")`).test(code));
  const file = `${FOLDER}/rules/s${at}.ts`;
  writeFileSync(file, `/** Whatever it is. */
import { ${uses(LOX, ["rule", "atMost", ...(limit || isNear ? ["Length"] : [])]).join(", ")} } from "loxodrome/rules";
import { ${uses(KINDS, [kind]).join(", ")} } from "../kinds.ts";
${top}
export default rule({
  id: "s.n${at}",
  version: 1,
  each: ${kind},
  limit: atMost("max_${limit ? "size_mm" : "ones"}"${limit}),
  shows: ["first"],
  ${isNear ? 'reach: new Length(9, "m"),' : ""}
  judge(it) {
${body}
  },
  examples: [],
});
`);
  writeFileSync(file.replace(".ts", ".toml"), `severity = "info"\nmax_${limit ? "size_mm" : "ones"} = ${limit ? "-1000000000000" : "-9007199254740991"}\nwhy = "To see each value"\n`);
  return { ...one, file, line: readFileSync(file, "utf8").split("\n").indexOf(body.split("\n")[0]) + 1 };
});
// One look at the types of all of them: asking anew for each would take most of the time.
const project = open(`${FOLDER}/tsconfig.json`);
const found = Object.groupBy(problems(project, all.map(({ file }) => file)), (text) => text.split(":")[0]);
const core = await loadCore(readFileSync("page/engine.wasm"));
const measures = [new Measures(core, JSON.stringify(layout), readFileSync(MEASURES))];
const map = openMap(core, JSON.stringify(layout), JSON.stringify(MAP));
const { _said, draw, mm } = await import(resolve("typescript/rules.ts"));
written.set(`${FOLDER}/kinds.ts`, []);
const { DECLARED: declared, LAYOUT: schema, Chute } = await import(`${FOLDER}/kinds.ts`);

// A survey must expose the original input, even when ordinary arithmetic rounds it.
const fine = mm(2000.0000001);
assert.equal(fine.base, 2000000);
const sample = draw(Chute, "C", [[0, 0], [2, 0]], {}, [fine, mm(2000)]);
assert.deepEqual(sample.values.geometry.map((v) => v[2].count), [2000.0000001, 2000000]);

/** The module of a snippet, or why there is none. */
async function built({ file }) {
  const bad = found[file.slice(resolve("").length + 1)];
  if (bad) return { why: bad.join("\n") };
  const base = file.replace(".ts", "");
  try {
    let rule;
    try {
      written.set(file, constants(project.program.getSourceFile(file)));
      ({ default: rule } = await import(file));
    } catch (wrong) {
      return { why: toldOf(wrong) };
    }
    writeFileSync(`${base}.said.json`, JSON.stringify(_said(rule, { schema, declared, words: {}, text: "Whatever." })));
    const takes = [rule.each.name];
    const tree = read({ ...project, layout, folder: FOLDER, rule: file, takes, isCount: !rule.limit.of, labels: rule.shows ?? [], place: places });
    writeFileSync(`${base}.tree.json`, JSON.stringify(tree));
  } catch (why) {
    if (!(why instanceof Refused)) throw why;
    return { why: `${places(why.file)(why.start).slice(0, 2).join(":")}: ${why.message}`, isEarly: true };
  }
  writeFileSync(`${base}.json`, tool("lox-schema", "fill", SCHEMA, `${base}.said.json`, `${base}.toml`));
  const { status, stderr } = spawnSync(`${TOOLS}/lox-compile`, [`${base}.tree.json`, `${FOLDER}/kinds.py`, `${base}.json`, `${base}.wasm`], { encoding: "utf8" });
  return status ? { why: stderr } : { base };
}
const says = (rule) => {
  try {
    core.select(map);
    return { said: rule.all() };
  } catch ({ message }) {
    return { stopped: message };
  }
};

for (const one of all) {
  const { why, base } = await built(one);
  const name = `${one.kind}: ${one.top} ${one.body}`;
  if ("says" in one) {
    const isSaid = why && one.says.split("|").some((text) => why.includes(text));
    if (!isSaid) wrong.push(`${name}\n    is not refused with "${one.says}", but ${why ?? "it is built"}`);
    continue;
  }
  if (why) {
    wrong.push(`${name}\n    is refused: ${why.trim()}`);
    continue;
  }
  const rule = new Rule(core, JSON.stringify(layout), readFileSync(`${base}.wasm`), measures);
  const by = await reference(core, layout, JSON.parse(readFileSync(`${base}.json`, "utf8")), one.file, measures, one.arithmetic);
  const [is, wanted] = [says(rule), says(by)];
  if (one.stops && (!is.stopped?.includes(one.stops) || !wanted.stopped?.includes(one.stops))) {
    wrong.push(`${name}\n    expected "${one.stops}" from both runs, got ${is.stopped} and ${wanted.stopped}`);
  }
  if (Boolean(is.stopped) !== Boolean(wanted.stopped) || !same(is.said ?? null, wanted.said ?? null)) {
    const short = (said) => said.stopped ?? JSON.stringify([said.said.findings.map(({ subjects, measured, at, shown }) => [subjects, measured, at, shown]), said.said.gaps, said.said.not_in_data]);
    wrong.push(`${name}\n    module: ${short(is)}\n    Node:   ${short(wanted)}`);
  }
}
project.close();
console.log(wrong.length ? wrong.join("\n") : `${all.length} snippets in TypeScript mean what they say`);
process.exitCode = wrong.length ? 1 : 0;
