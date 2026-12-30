// Judges with a rule in TypeScript as Node runs it, with `rules.ts` around it: what its lines mean by the language itself.
// The compiled module has to say the same.

import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { SyntaxKind as Is } from "typescript/ast";
import { API } from "typescript/sync";

import { ask, Rule, start } from "../page/rules.mjs";
import { scripts } from "../typescript/scripts-in-node.mjs";

/** A section `rule` and nothing else, as bytes of a module. */
function onlySaid(said) {
  const size = (count) => (count < 128 ? [count] : [(count % 128) + 128, ...size(count >> 7)]);
  const name = Buffer.from("\x04rule");
  const text = Buffer.from(JSON.stringify(said));
  return Buffer.concat([Buffer.from("\0asm\x01\0\0\0"), Buffer.from([0, ...size(name.length + text.length)]), name, text]);
}

const names = [...readFileSync("typescript/core.d.ts", "utf8").matchAll(/export function (\w+)/g)].map(([, name]) => name);
const lox = scripts(names.map((name) => `export const ${name} = (...given) => globalThis.core.${name}(...given);`).join("\n"), prepare);

// Keep equality and array membership as they are. Only wrap receivers of
// searches, including literal receivers, without changing String.prototype.
const tests = ["includes", "startsWith", "endsWith"];
function prepare(path, source) {
  if (!tests.some(name => source.includes(name))) return source;
  const insert = [];
  const identifiers = new Set();
  function visit(node) {
    if (node.kind === Is.Identifier) identifiers.add(node.text);
    const call = node.expression;
    if (node.kind === Is.CallExpression && call.kind === Is.PropertyAccessExpression && tests.includes(call.name.text)) {
      insert.push([call.expression.getStart(), true], [call.expression.end, false]);
    }
    node.forEachChild(visit);
  }
  const api = new API();
  try {
    visit(api.createSourceFile(path, source).sourceFile);
  } finally {
    api.close();
  }
  if (!insert.length) return source;
  // Import under a name absent from every scope, including escaped identifiers.
  let receiver = "_textReceiver";
  while (identifiers.has(receiver)) receiver += "_";
  for (const [at, open] of insert.sort(([a], [b]) => b - a)) {
    source = source.slice(0, at) + (open ? receiver + "(" : ")") + source.slice(at);
  }
  return source + `\nimport { textReceiver as ${receiver} } from ${JSON.stringify(import.meta.url)};\n`;
}

const tooLong = (text) => text.length > 4096 || Buffer.byteLength(text) > 4096;
export function textReceiver(text) {
  if (typeof text !== "string") return text;
  const test = (name) => (part) => {
    if (tooLong(text) || tooLong(part)) throw globalThis.core.textGap;
    return text[name](part);
  };
  return { includes: test("includes"), startsWith: test("startsWith"), endsWith: test("endsWith") };
}

/** Make it from the file of the rule and from what `lox-schema fill` says about it. `layout` is the schema as data. */
export async function reference(core, layout, said, file, measures, arithmetic) {
  const { _Unknown } = await import(lox);
  const { default: rule } = await import(pathToFileURL(file).href);
  const labels = rule.shows ?? [];
  const every = {
    ...said, labels, kinds: [], files: [file],
    properties: layout.kinds.flatMap((kind) => kind.properties.map((one) => [kind.name, one.name])),
    texts: layout.kinds.flatMap((kind) => kind.properties.flatMap((one) => one.choices ?? [])),
  };
  // A gap about a rule literal uses -3 minus its index in the text table.
  const textGap = new _Unknown("cannot_measure", -3 - every.texts.length, "text");
  every.texts.push("text over 4096 UTF-8 bytes");
  const ref = new (inNode((...given) => judge(rule, _Unknown, arithmetic, ...given)))(core, JSON.stringify(layout), onlySaid(every), measures);
  ref.labels = labels;
  ref.textGap = textGap;
  return ref;
}

// Where a module leaves its answer: `contract.md`.
const [VALUE, PLACE, SHOWN, REASON, LIST, ENTRIES] = [16, 24, 28, 32, 64, 128];

/** Judge as a module does, and leave the answer in `view`. */
function judge(rule, Unknown, arithmetic, view, first, second) {
  const put = (at, value) => view.setInt32(at, value, true);
  const link = "from" in rule.each ? rule.each : null;
  const from = link ? link.from : rule.each;
  let said;
  try {
    const it = new from(first);
    if (arithmetic?.(it)) throw new Unknown("arithmetic", first);
    said = link ? rule.judge(it, new (link.to())(second)) : rule.judge(it);
  } catch (why) {
    if (!(why instanceof Unknown)) throw why;
    why.numbers.forEach((one, at) => put(REASON + 4 * at, one));
    return 2;
  }
  if (said === null) return 1;
  const all = typeof said === "object" && "value" in said ? said : { value: said };
  const [value, isWhole] = [Number(all.value), !rule.limit.of];
  if (!Number.isFinite(value) || (isWhole && !Number.isSafeInteger(value))) throw new TypeError(`${rule.id} measured ${value}`);
  if (isWhole) view.setBigInt64(VALUE, BigInt(value), true);
  else view.setFloat64(VALUE, value, true);
  put(PLACE, all.at?._number ?? -1);
  const shown = Object.entries(all.show ?? {});
  put(SHOWN, shown.length ? LIST : 0);
  put(LIST, shown.length);
  put(LIST + 8, ENTRIES);
  shown.forEach(([name, place], at) => {
    const label = (rule.shows ?? []).indexOf(name);
    if (label < 0) throw new TypeError(`${rule.id} shows ${name}: list it in \`shows\``);
    put(ENTRIES + 16 * at, label);
    put(ENTRIES + 16 * at + 8, place._number);
  });
  return 0;
}

const inNode = (run) => class extends Rule {
  start(before) {
    const { core, facts, number } = this;
    if (before) return;
    const texts = ask(core, "report_texts", "", number);
    const parts = this.measures.map((one) => ({
      facts: one.facts, exports: start(core, one.module, one.facts, ask(core, "measures_texts", "", one.number)),
    }));
    const memory = new WebAssembly.Memory({ initial: 1 });
    const view = new DataView(memory.buffer);
    globalThis.core = {
      ...core,
      textGap: this.textGap,
      number_of: (thing, at) => core.number_of(thing, facts.properties[at]),
      text_of: (thing, at) => core.text_of(thing, facts.properties[at]),
      written: (thing, at) => core.written(thing, facts.properties[at]),
      links_to: (thing, at, other) => core.links_to(thing, facts.properties[at], other),
      incoming: (thing, at) => core.incoming(thing, facts.properties[at]),
      link_count: (thing, at) => core.link_count(thing, facts.properties[at]),
      link_at: (thing, at, one) => core.link_at(thing, facts.properties[at], one),
      text_number: (at) => texts[at],
      text: (number) => ask(core, "text", "", number),
      label: (name) => this.labels.indexOf(name),
      measure: (name, ...given) => {
        const [from, own] = name.split(".");
        return from === "core" ? core[own](...given) : parts.find(({ exports }) => exports[own]).exports[own](...given);
      },
      fault: (wrong) => {
        throw wrong;
      },
    };
    this.run = (first, second) => run(view, first, second);
    this.memory = memory;
    this.parts = [{ facts, exports: { memory } }, ...parts];
  }
};
