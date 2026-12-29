// `node said.mjs FOLDER RULE.ts`: what the rule says about itself, as JSON. It runs the file as any other script, but
// nothing judges here: that is for the compiled module. `FOLDER` has the schema, and `RULE.ts` lies below it. What comes
// in says where the constants of each file stand, as JSON: `written` in `scripts-in-node.mjs`.

import { existsSync, readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { join, relative, resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { checkedPath, scripts, toldOf, written } from "./scripts-in-node.mjs";

// An example has to be the same tomorrow.
delete Math.random;
delete globalThis.Date;
if (process.env.LOX_DECLARATION_ROOT) {
  const { observe } = await import("./resources.mjs");
  observe(process.env.LOX_DECLARATION_ROOT, process.env.LOX_WATCH_INPUTS);
}
const [folder, rule] = process.argv.slice(2).map((path) => resolve(path));
const read = (file) => readFileSync(file, "utf8");

// Any number of a measurement could be a sound one, and would go into an example.
const lox = scripts(`export const measure = (name) => {
  const own = name.split(".")[1].replace(/_(.)/g, (_, letter) => letter.toUpperCase());
  throw new Error(\`\${own} measures only while the rule judges. Write out what its examples need\`);
};
export const why = () => -1, list_new = () => -1, list_add = () => -1;`);

// Prepare Node's TypeScript support before the checker supplies the constants.
stripTypeScriptTypes("");
for (const [path, places] of JSON.parse(readFileSync(0, "utf8"))) written.set(path, places);

// The digest that `lox-schema layout` prints: whoever changes the words has to build the rule again.
const digest = (bytes) =>
  bytes.reduce((hash, byte) => BigInt.asUintN(64, (hash ^ BigInt(byte)) * 0x100000001b3n), 0xcbf29ce484222325n).toString(16).padStart(16, "0");
const words = join(folder, "words.ts");

/** Which line of the user, if one of them is in it, and what went wrong. */
function told(wrong) {
  const text = toldOf(wrong);
  const lines = [...String(wrong?.stack).matchAll(/(file:\/\/[^\s():]+\.ts):(\d+):(\d+)/g)]
    .map(([, url, line, column]) => ({ path: checkedPath(url), line, column }))
    .find(({ path }) => path.startsWith(`${folder}/`) && path !== join(folder, "kinds.ts"));
  return lines ? `${relative("", lines.path)}:${lines.line}:${lines.column}: ${text}` : `${relative("", rule)}: ${text}`;
}

try {
  const { default: made } = await import(pathToFileURL(rule).href);
  if (!made?.each) throw new Error("a rule is `export default rule({ … })`");
  const { DECLARED: declared, LAYOUT: schema } = await import(pathToFileURL(join(folder, "kinds.ts")).href);
  const { _said } = await import(lox);
  const [, comment = ""] = read(rule).match(/^\/\*\*(.*?)\*\//s) ?? [];
  const text = comment.split("\n").map((line) => line.replace(/^\s*\*?/, "").trim()).join("\n").trim();
  const said = _said(made, { schema, declared, text, words: existsSync(words) ? { "words.ts": digest(readFileSync(words)) } : {} });
  process.stdout.write(JSON.stringify(said));
} catch (wrong) {
  console.error(told(wrong));
  process.exitCode = 1;
}
