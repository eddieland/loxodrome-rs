// Judges with a rule in TypeScript as Node runs it, with `rules.ts` around it: what its lines mean by the language itself.
// The compiled module has to say the same.

import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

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
const lox = scripts(names.map((name) => `export const ${name} = (...given) => globalThis.core.${name}(...given);`).join("\n"));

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
  const ref = new (inNode((...given) => judge(rule, _Unknown, arithmetic, ...given)))(core, JSON.stringify(layout), onlySaid(every), measures);
  ref.labels = labels;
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
    const texts = ask(core, "rule_texts", "", number);
    const parts = this.measures.map((one) => ({
      facts: one.facts, exports: start(core, one.module, one.facts, ask(core, "measures_texts", "", one.number)),
    }));
    const memory = new WebAssembly.Memory({ initial: 1 });
    const view = new DataView(memory.buffer);
    globalThis.core = {
      ...core,
      number_of: (thing, at) => core.number_of(thing, facts.properties[at]),
      text_of: (thing, at) => core.text_of(thing, facts.properties[at]),
      written: (thing, at) => core.written(thing, facts.properties[at]),
      nearest_unlinked: (thing, within, at) => core.nearest_unlinked(thing, within, facts.properties[at]),
      links_to: (thing, at, other) => core.links_to(thing, facts.properties[at], other),
      link_count: (thing, at) => core.link_count(thing, facts.properties[at]),
      link_at: (thing, at, one) => core.link_at(thing, facts.properties[at], one),
      text_number: (at) => texts[at],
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
