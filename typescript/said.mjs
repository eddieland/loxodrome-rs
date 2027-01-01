// A thread of `build.mjs`: what a rule says about itself, as JSON. It runs the file as any other script, but nothing
// judges here: that is for the compiled module. `folder` has the schema, and `rule` lies below it. `written` and `sources`
// are those of `scripts-in-node.mjs`.

import { existsSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parentPort, workerData } from "node:worker_threads";

import { scripts, sources, toldOf, written } from "./scripts-in-node.mjs";

// An example has to be the same tomorrow.
delete Math.random;
delete globalThis.Date;
const { folder, rule } = workerData;
for (const [path, places] of workerData.written) written.set(path, places);
for (const [path, text] of workerData.sources) sources.set(path, text);
const read = (file) => readFileSync(file, "utf8");

// Any number of a measurement could be a sound one, and would go into an example.
const lox = scripts(`export const measure = (name) => {
  const own = name.split(".")[1].replace(/_(.)/g, (_, letter) => letter.toUpperCase());
  throw new Error(\`\${own} measures only while the rule judges. Write out what its examples need\`);
};
export const why = () => -1, list_new = () => -1, list_add = () => -1;`);

// The digest that `lox-schema layout` prints: whoever changes the words has to build the rule again.
const digest = (bytes) =>
  bytes.reduce((hash, byte) => BigInt.asUintN(64, (hash ^ BigInt(byte)) * 0x100000001b3n), 0xcbf29ce484222325n).toString(16).padStart(16, "0");
const words = join(folder, "words.ts");

/** Which line of the user, if one of them is in it, and what went wrong. */
function told(wrong) {
  const text = toldOf(wrong);
  const lines = [...String(wrong?.stack).matchAll(/(file:\/\/[^\s():]+\.ts):(\d+):(\d+)/g)]
    .map(([, url, line, column]) => ({ path: fileURLToPath(url), line, column }))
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
  parentPort.postMessage({ said: JSON.stringify(said) });
} catch (wrong) {
  parentPort.postMessage({ wrong: told(wrong) });
}
