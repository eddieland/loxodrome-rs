// For the three park rules only. Give the current engine a bound declaration
// after comparing the expectations carried by the original, unmodified code.
import assert from "node:assert/strict";
import { isDeepStrictEqual as same } from "node:util";
import { Rule } from "../../page/rules.mjs";

// Use a deliberately unsupported format for the experiment.
const SKETCH = 0;
const table = (layout, name) => layout.kinds.find(k => k.name === name);
const field = (layout, kind, name) => table(layout, kind)?.properties.find(p => p.name === name);
const below = (layout, kind) => layout.kinds.filter(k => k.number !== null && (k.name === kind || k.is.includes(kind)));

// Start with the imports, then add the reads made on behalf of the rule.
// Both ends of post.near have age_group. Neither is a Wasm property import.
function expects(layout, { rule, kinds, properties }) {
  const scope = new Set([rule.kind, ...kinds]);
  const columns = {};
  function read(owner, name) {
    const key = owner + "." + name;
    if (columns[key]) return columns[key];
    const p = field(layout, owner, name);
    if (!p) throw Error(`This rule needs ${key}, which is missing.`);
    const { number, ...facts } = p;
    columns[key] = facts;
    if (facts.choices) facts.choices = [...facts.choices].sort();
    if (facts.link) scope.add(facts.type);
    if (facts.reverse_of) read(facts.type, facts.reverse_of);
    return facts;
  }
  for (const pair of properties) read(...pair);
  const ends = [rule.kind];
  if (rule.link) ends.push(read(rule.kind, rule.link).type);
  const selectors = rule.exceptions.flatMap(e => Object.keys(e.where));
  for (const end of ends) for (const name of selectors) read(end, name);

  const covers = {};
  for (const name of scope) {
    const k = table(layout, name);
    if (!k) throw Error(`This rule needs the missing kind ${name}.`);
    const leaves = below(layout, name).map(k => k.name).sort();
    covers[name] = { about: k.about, is: k.is, leaves };
    for (const leaf of leaves) scope.add(leaf);
    // Every drawing used here is named geometry, including the default pin.
    if (field(layout, name, "geometry")) read(name, "geometry");
  }
  const by = layout.limits_by.filter(name => selectors.includes(name));
  const quantity = rule.limit.value.of;
  return { crs: layout.crs, by, covers, columns, units: layout.quantities[quantity] ?? null };
}

function compare(old, now) {
  const notes = [];
  for (const [name, before] of Object.entries(old.covers)) {
    const after = now.covers[name];
    const added = after?.leaves.find(k => !before.leaves.includes(k));
    if (added) throw Error(`${name} now includes ${added}. Check that this rule applies to it.`);
    if (!same(before, after)) throw Error(`The meaning or membership of ${name} changed. Check its scope.`);
  }
  for (const [key, before] of Object.entries(old.columns)) {
    const after = now.columns[key];
    if (!after) throw Error(`This rule can no longer read ${key}.`);
    for (const name of Object.keys({ ...before, ...after })) {
      if (same(before[name], after[name])) continue;
      if (name === "severity" || name === "height_severity") {
        notes.push(`${key} now reports ${name} ${after[name]}.`);
        continue;
      }
      if (name === "about") {
        throw Error(`Check the meaning of ${key}. It used to say “${before.about}” and now says “${after.about}”`);
      }
      if (name === "choices") {
        const added = after.choices?.find(value => !before.choices?.includes(value));
        if (added) throw Error(`${key} now allows “${added}”. This rule only knew ${before.choices.join(" and ")}.`);
      }
      throw Error(`${key} needs ${name} ${JSON.stringify(before[name])}, found ${JSON.stringify(after[name])}.`);
    }
  }
  if (!same(Object.keys(old.columns).sort(), Object.keys(now.columns).sort())) throw Error("A new drawing affects this rule.");
  if (!same(old.by, now.by)) throw Error(`This rule needs ${old.by.join(", ")} in that order in limits_by.`);
  if (!same(old.units, now.units)) throw Error("The units used for this limit changed.");
  if (old.crs !== now.crs) throw Error(`This rule needs ${old.crs} coordinates.`);
  return notes;
}

// The build replaces only the rule custom section. A normal host refuses
// these modules, even if the only change is prose and the digest is equal.
function section(json) {
  const body = Buffer.concat([Buffer.from("\x04rule"), json]);
  const size = [0];
  for (let n = body.length; ; n >>>= 7) {
    size.push(n < 128 ? n : 128 | (n & 127));
    if (n < 128) break;
  }
  return Buffer.concat([Buffer.from(size), body]);
}

export function pack(layout, bytes) {
  const [raw] = WebAssembly.Module.customSections(new WebAssembly.Module(bytes), "rule");
  const said = JSON.parse(Buffer.from(raw));
  assert.equal(said.format, 2);
  assert.equal(said.schema, layout.digest);
  said.format = SKETCH;
  assert.deepEqual(said.measures, {});
  if (said.rule.id === "post.load") {
    // Hand audit of post_load.rs, standing in for a Rust printer. Keep the
    // old local indices for gaps and enum text lookup. No other Rust rule.
    assert.deepEqual(said.reads, ["kind", "link_at", "link_count", "name", "text_of"]);
    const names = [["post", "carries"], ["frame", "age_group"]];
    assert.equal(said.files[0], "rules/post_load.rs");
    said.rust = {
      slots: names.map(pair => field(layout, ...pair).number),
      kinds: Object.fromEntries(below(layout, "frame").map(k => [k.name, k.number])),
    };
    said.properties = names;
    said.kinds = ["frame"];
  }
  said.schema = expects(layout, said);
  const original = section(Buffer.from(raw));
  const at = bytes.indexOf(original);
  assert(at >= 0);
  const replacement = section(Buffer.from(JSON.stringify(said)));
  return Buffer.concat([bytes.subarray(0, at), replacement, bytes.subarray(at + original.length)]);
}

// Only this sketch pays per call. Translate embedded slots going in and
// concrete kind numbers coming back from the new map.
function adaptRust(host, core, layout, rust, properties) {
  const slots = Array(Math.max(...rust.slots) + 1).fill(-1);
  rust.slots.forEach((slot, i) => { slots[slot] = field(layout, ...properties[i]).number; });
  const kinds = new Map(below(layout, "frame").map(k => [k.number, rust.kinds[k.name]]));
  host.kind = thing => kinds.get(core.kind(thing)) ?? -1;
  for (const word of ["link_count", "link_at", "text_of"]) {
    host[word] = (thing, slot, ...rest) => {
      if (!(slots[slot] >= 0)) throw Error(`Unexpected Rust property ${slot}.`);
      return core[word](thing, slots[slot], ...rest);
    };
  }
  return slots;
}

export function open(core, layout, bytes) {
  const schema = JSON.stringify(layout);
  const host = { ...core };
  let notes, slots;
  // Adapt open_rule alone. All the normal checks on the layout, helper
  // digests, imports, map and examples still run. Never edit a saved module.
  host.call = (op, arg, n) => {
    if (op !== "open_rule") return core.call(op, arg, n);
    const [, text, file, profile] = JSON.parse(arg);
    const { schema: old, rust, ...said } = JSON.parse(text);
    if (said.format !== SKETCH || !old?.columns || file || profile) {
      throw Error("Use a park sketch module with its own settings.");
    }
    notes = compare(old, expects(layout, said));
    if (rust) slots = adaptRust(host, core, layout, rust, said.properties);
    const bound = JSON.stringify({ ...said, format: 2, schema: layout.digest });
    return core.call(op, JSON.stringify([schema, bound, file, profile]), n);
  };
  const rule = new Rule(host, schema, bytes);
  if (slots) rule.facts.properties = slots; // PROPERTY in a gap is a local index.
  try {
    const wrong = rule.check();
    if (wrong.length) throw Error(wrong.join(" "));
    return { rule, notes };
  } catch (error) {
    rule.close();
    throw error;
  }
}
