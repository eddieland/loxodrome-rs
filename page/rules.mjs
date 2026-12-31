// Judges with rules that are WebAssembly modules, over the core. No dependencies.
//
// A module says in its section `rule` what it needs. Nothing here knows in which language it was written.

const decoder = new TextDecoder();
// What `judge` of a module gives back, and where its memory then has the answer: `contract.md`.
const [MEASURED, NOTHING, NO_VERDICT] = [0, 1, 2];
const [VALUE, PLACE, SHOWN, REASON, ABOUT, SUBJECT, PROPERTY, STOPPED, WHY] = [16, 24, 28, 32, 36, 40, 44, 48, 52];
const SHOWN_EACH = 16;
// The first number that is no text of a map, and the ones below it.
const ABSENT = -3;
// Of what a module says about why it stopped, in bytes.
const LONGEST = 300;
const NEXT = -2;

/** What the core answered, as JSON. */
function answer(text) {
  const [good, said] = JSON.parse(text);
  if (!good) throw new Error(said);
  return said;
}

/** A call of the core with a text. */
export const ask = (core, name, text = "", number = 0) => answer(core.call(name, text, number));

/** Resolve host failures in the same Rust catalogue as the native command. */
export const diagnostic = (core, kind) => ask(core, "diagnostic", kind);

function checked({ Ok, Err }) {
  if (Err) throw Object.assign(new Error(Err[0]), { code: Err[1] });
  return Ok;
}

function refusal(core, kind, message) {
  return Object.assign(new Error(message), { code: diagnostic(core, kind) });
}

/** Tie the displayed threshold to its limit and explain a variable breach. */
export function describeLimit({ name, upper, break_at, certain, alternatives, comparison }, threshold) {
  if (break_at) threshold += " (equality fails)";
  if (upper) {
    name += `, ${upper.name}`;
    threshold = `between ${threshold} and ${threshold.replace(/^-?\d+/, String(upper.value))}`;
  }
  if (comparison) threshold += ` (${comparison})`;
  const others = alternatives.join(", ");
  if (certain) return `${threshold} (${name}${others ? `, possibly also ${others}` : ""})`;
  const possible = others ? ` Other possible breaches include ${others}.` : "";
  return `${threshold} (${name}, possible breach). At least one limit is broken.${possible}`;
}

/** The numbers of the texts of a module while there is no map. */
const absent = ({ texts }) => Array.from({ length: texts }, (_, at) => ABSENT - at);

// The engine's public words are the same for every map. A profiler that
// wraps the engine to count calls has a table of its own.
const publicWords = new WeakMap();

/** Start a module with what its facts and the open map say. */
export function start(core, module, facts, texts, more = {}) {
  const numbered = (all) => Object.fromEntries(all.map((one, at) => [at, one]));
  // Bind only public words. Each checks the read in WebAssembly, so a
  // successful call between modules never needs to enter JavaScript.
  let words = publicWords.get(core);
  if (!words) {
    words = Object.fromEntries(ask(core, "words").map((name) => [name, core[name]]));
    publicWords.set(core, words);
  }
  const { exports } = new WebAssembly.Instance(module, {
    core: words,
    property: numbered(facts.properties),
    kind: numbered(facts.covers.map((covers) => BigInt.asIntN(64, BigInt(covers)))),
    text: { ...numbered(texts), number: (at) => texts[at] },
    ...more,
  });
  return exports;
}

/** Open a map: the schema as `lox-schema layout` prints it, and rows with names and units. Both are texts. */
export function openMap(core, schema, rows) {
  const number = ask(core, "open_map", schema);
  try {
    ask(core, "edit", rows);
  } catch (wrong) {
    core.drop_map(number);
    throw wrong;
  }
  return number;
}

/** What a rule says of the open map, or why it stopped, for `together`. */
export function heard(core, rule, options) {
  const { id, trial, kinds } = rule.facts;
  const build = rule.build;
  try {
    const said = rule.all(options);
    return { id, trial, kinds, build, said, notes: ask(core, "rule_notes", "", rule.number) };
  } catch ({ message, code }) {
    return { id, trial, kinds, build, why: message, code: code ?? diagnostic(core, "Answer") };
  }
}

/**
 * What all rules say of the open map, in one. A rule that stops is set aside, and the others go on: `stopped` says which
 * ones and why. A loop without an end stops here only if the module has limits of its own. `tried` has the same lists for
 * the rules that are on trial, and `notes` says what is odd about the profile that the rules were opened with.
 * `refused` has what `new Rule` threw for those that are not there: they stand in `stopped` too,
 * and with `trial: true` in that of `tried`.
 */
export function report(core, rules, profile = "", refused = [], { recordPasses = false, recordSkips = false } = {}) {
  const all = [...refused.map(notThere), ...rules.map((rule) => heard(core, rule, { recordPasses, recordSkips }))];
  return together(core, all, [], profile, undefined, recordPasses, recordSkips);
}

// UTF-16 order differs from Rust and Python for some non-BMP rule ids.
function byCodePoint(a, b) {
  for (let i = 0; i < a.length && i < b.length; i++) {
    if (a[i] !== b[i]) return a.codePointAt(i) - b.codePointAt(i);
  }
  return a.length - b.length;
}

/** What stands in a report for a rule that `new Rule` refused. */
export const notThere = ({ rule = null, message, trial = false, build, code }) => ({ id: rule, trial, build, why: message, code });

/** The same from what was `heard` of some rules. `silent` are the ids of those that are here and said nothing yet. */
export function together(core, all, silent, profile = "", checks = ask(core, "validation", profile), recordPasses = false, recordSkips = false) {
  const lists = () => ({ findings: [], gaps: [], not_in_data: {}, stopped: [] });
  const builds = Object.fromEntries(all.filter(one => one.build).map(({ id, build }) => [id, { ...build }]));
  const out = { problems: [], builds, ...lists(), tried: lists() };
  // A checked join has the source's inventory, regardless of the selected map.
  const missing = checks.missing_tables ?? ask(core, "missing_tables",
    JSON.stringify(all.filter(one => one.kinds).map(({ id, kinds }) => [id, kinds])));
  if (Object.keys(missing).length) out.missing_tables = missing;
  if (recordPasses) {
    out.passed = [];
    out.tried.passed = [];
  }
  if (recordSkips) { out.skipped = []; out.tried.skipped = []; }
  const ids = [...all.map(({ id }) => id), ...silent].filter((id) => id !== null);
  for (const finding of checks.findings) out.findings.push(finding);
  const notes = ask(core, "strangers", JSON.stringify([profile, ids.concat(checks.ids)]));
  for (const note of checks.notes) notes.push(note);
  for (const { id, trial, said: one, why, code, notes: own } of all) {
    const said = trial ? out.tried : out;
    if (!one) {
      said.stopped.push({ rule: id, why, code: code ?? diagnostic(core, "Module") });
      continue;
    }
    if (recordSkips) {
      for (const row of one.skipped ?? []) said.skipped.push(row);
    }
    // One by one: a call takes only so many values.
    if (recordPasses) {
      for (const key of one.passed) said.passed.push(key);
      for (const row of one.pass_readings ?? []) (said.pass_readings ??= []).push(row);
    }
    for (const finding of one.findings) said.findings.push(finding);
    for (const gap of one.gaps) said.gaps.push(gap);
    for (const [what, count] of Object.entries(one.not_in_data)) said.not_in_data[what] = (said.not_in_data[what] ?? 0) + count;
    for (const text of own) notes.push([id, text]);
  }
  const by = (...names) => (one, other) => {
    const name = names.find((name) => one[name] !== other[name]);
    return name ? byCodePoint(one[name] ?? "", other[name] ?? "") : 0;
  };
  for (const said of [out, out.tried]) {
    if (Object.keys(said.not_in_data).length) said.not_in_data_code = diagnostic(core, "NotInData");
    if (recordPasses) said.passed.sort(byCodePoint);
    said.skipped?.sort((a, b) => byCodePoint(a.key, b.key));
    said.pass_readings?.sort((a, b) => byCodePoint(a.key, b.key));
    said.findings.sort(by("key"));
    said.gaps.sort(by("rule", "key", "reason", "about"));
  }
  return { ...out, notes: notes.map(([rule, text]) => ({ rule, text })).sort(by("rule", "text")) };
}

/** Measurements that rules call, from the bytes of their module. The core refuses those of another edition than `schema` has. */
export class Measures {
  constructor(core, schema, bytes) {
    this.core = core;
    this.number = answer(core.measures(schema, bytes));
    try {
      this.module = new WebAssembly.Module(bytes);
      this.facts = ask(core, "measures_facts", "", this.number);
    } catch (wrong) {
      this.close();
      throw wrong;
    }
  }

  /** Free them. Close the rules that call them first. */
  close() {
    ask(this.core, "drop_measures", "", this.number);
  }
}

/**
 * A rule from the bytes of its module, for maps on a schema. Of `measures` it takes those that it calls. Ask `check` before
 * you believe what it says of a map. `file` is the one beside the rule, if it is newer than the module, and `profile` lies
 * on top: both are TOML, as they are.
 */
export class Rule {
  constructor(core, schema, bytes, measures = [], { file = "", profile = "" } = {}) {
    if (typeof core.judge_nothing !== "function") throw new Error("Update the engine to finish calls without readings.");
    this.core = core;
    this.module = new WebAssembly.Module(bytes);
    const sections = WebAssembly.Module.customSections(this.module, "rule");
    if (!sections.length) throw refusal(core, "Section", "this module does not say which rule it is");
    if (sections.length > 1) throw refusal(core, "Section", "the rule section appears twice");
    const said = decoder.decode(sections[0]);
    this.schema = schema;
    this.said = said;
    try {
      this.number = checked(ask(core, "open_diagnostic", JSON.stringify([schema, said, file, profile])));
    } catch (wrong) {
      // So that `report` can say which one is not there.
      let rule;
      try { rule = JSON.parse(said)?.rule; } catch { throw wrong; }
      const build = rule && { version: rule.version, module: core.digest(bytes) };
      throw Object.assign(wrong, { rule: rule?.id, build });
    }
    try {
      this.facts = ask(core, "rule_facts", "", this.number);
      this.build = { version: this.facts.version, module: core.digest(bytes) };
      const reads = WebAssembly.Module.imports(this.module).filter(i => i.module === "core").map(i => i.name).sort();
      if (this.facts.reads && JSON.stringify(reads) !== JSON.stringify(this.facts.reads)) {
        throw refusal(core, "Reads", "The rule's recorded reads disagree with its imports.");
      }
      const called = Object.entries(this.facts.measures).map(([name, edition]) => {
        // Not only the name: they can be open for another edition of the schema.
        const one = measures.find(({ facts }) => facts.measures[name] === edition);
        if (one) return one;
        throw refusal(core, "Measure", `${this.facts.id} calls ${name}, and nobody handed over the module that measures it, in the edition ${edition}`);
      });
      this.measures = [...new Set(called)];
      // No map yet, so none of the texts is there.
      this.start(absent);
    } catch (wrong) {
      this.close();
      throw Object.assign(wrong, { rule: this.facts?.id, build: this.build, code: wrong.code ?? diagnostic(core, this.facts ? "Start" : "Bind") });
    }
  }

  /** Free it. */
  close() {
    this.core.drop_rule(this.number);
  }

  /** Keep readings on this map for later settings changes. */
  remember(yes = true) {
    this.core.judge_remember(this.number, Number(yes));
  }

  /** Replace settings, leaving examples on the original defaults. */
  lay({ file = "", profile = "" } = {}) {
    const next = ask(this.core, "open_rule", JSON.stringify([this.schema, this.said, file, profile]));
    this.core.judge_reuse(this.number, next);
    this.core.drop_rule(this.number);
    this.number = next;
    this.facts = ask(this.core, "rule_facts", "", next);
  }

  /** Judge the open map. */
  all({ recordPasses = false, recordSkips = false } = {}) {
    if (recordPasses && !this.core.judge_passes) {
      throw new Error("This engine cannot record passing comparisons.");
    }
    if (recordSkips && !this.core.judge_skips) throw new Error("Rebuild the engine to record skips");
    this.core.judge_skips?.(this.number, Number(recordSkips));
    this.core.judge_passes?.(this.number, Number(recordPasses));
    this.start();
    this.everything();
    return checked(ask(this.core, "judge_result", "", this.number));
  }

  /**
   * What the examples of the rule expect and it does not say. Nothing if all is well. Each is judged forwards and then
   * backwards, because a rule that keeps something from one thing to the next can be right in one order only.
   */
  check() {
    return this.problems().map(({ message }) => message);
  }

  /** Keep the original order and the first reason for each distinct sentence. */
  problems() {
    const { core, number } = this;
    const before = core.selected();
    const wrong = new Map();
    let count;
    try {
      count = ask(core, "example_count", "", number);
    } catch (error) {
      throw refusal(core, this.facts.examples ? "NoFailure" : "EmptySuite", error.message);
    }
    for (let at = 0; at < count; at += 1) {
      let map;
      try {
        map = ask(core, "example_open", JSON.stringify([number, at]));
      } catch (error) {
        throw refusal(core, "Drawing", error.message);
      }
      try {
        this.start();
        for (const backwards of [false, true]) {
          this.everything(backwards);
          const problem = ask(core, "example_problem", JSON.stringify([number, at]));
          if (problem) {
            const [message, code] = problem;
            if (!wrong.has(message)) wrong.set(message, { message, code });
          }
        }
      } catch (error) {
        throw Object.assign(error, { code: error.code ?? diagnostic(core, "ExampleRun") });
      } finally {
        core.drop_map(map);
        core.select(before);
      }
    }
    return [...wrong.values()];
  }

  /**
   * Start the module anew, once for each map: it may not know anything of the one before. `report_texts` refuses a map on
   * another schema. Each map has other numbers for the same texts, and the module can ask for them as it starts. The
   * measurements that it calls start with it, and are linked straight to it.
   */
  start(before) {
    const { core, facts, number } = this;
    const texts = before ? before(facts) : ask(core, "report_texts", "", number);
    const parts = this.measures.map((one) => {
      const own = before ? before(one.facts) : ask(core, "measures_texts", "", one.number);
      return { facts: one.facts, exports: start(core, one.module, one.facts, own) };
    });
    // Another one of them can have the same name in another edition.
    const named = parts.flatMap((part) =>
      Object.keys(part.facts.measures)
        .filter((name) => facts.measures[name] === part.facts.measures[name])
        .map((name) => {
          const run = part.exports[name];
          if (part.facts.optional_drawings === facts.optional_drawings) return [name, run];
          return [name, (...args) => {
            const previous = core.set_optional_drawings(Number(part.facts.optional_drawings));
            try {
              return run(...args);
            } finally {
              core.set_optional_drawings(previous);
            }
          }];
        }));
    const exports = start(core, this.module, facts, texts, { measure: Object.fromEntries(named) });
    this.run = exports.judge;
    this.memory = exports.memory;
    this.parts = [{ facts, exports }, ...parts];
  }

  /** Judge each thing. After something went wrong, nothing of it is left: it would not be the whole answer. */
  everything(backwards = false) {
    try {
      this.each(backwards);
    } catch (wrong) {
      this.core.call("judge_said", "", this.number);
      throw wrong;
    }
  }

  each(backwards) {
    const { core, number } = this;
    const things = ask(core, "subjects", JSON.stringify(this.facts.kinds));
    for (const thing of backwards ? things.reverse() : things) {
      const count = core.judge_begin(number, thing);
      for (let at = 0; at < count; at += 1) {
        const other = core.judge_at(number, thing, at);
        if (other !== NEXT) this.one(thing, other);
      }
    }
  }

  one(first, second) {
    const { core, number } = this;
    let code;
    try {
      code = this.run(first, second);
    } catch (wrong) {
      const status = core.read_status();
      if (status === 1) {
        this.taken(core.judge_nothing(number));
        this.start();
        return;
      }
      if (status === 2) this.stopped(first, "invalid or expired geometry view", 0, this.facts, diagnostic(core, "View"));
      // The rule, or a measurement that it called.
      for (const { facts, exports } of this.parts) {
        const { buffer } = exports.memory;
        const memory = new DataView(buffer);
        const [line, address] = [memory.getInt32(STOPPED, true), memory.getUint32(WHY, true)];
        if (!line && !address) continue;
        const why = new Uint8Array(buffer).subarray(address, address + LONGEST);
        const text = address && decoder.decode(why.subarray(0, (why.indexOf(0) + 1 || LONGEST + 1) - 1));
        this.stopped(first, text || wrong.message, line, facts);
      }
      this.stopped(first, wrong.message, 0);
    }
    if (code === NOTHING) {
      const done = core.judge_emitted(number);
      return this.taken(done === 0 ? core.judge_nothing(number) : done);
    }
    // The memory of a module can grow, and then an older view is of nothing.
    const memory = new DataView(this.memory.buffer);
    const int = (at) => memory.getInt32(at, true);
    if (code === NO_VERDICT) {
      const { properties } = this.facts;
      this.taken(core.judge_gap(number, int(REASON), int(ABOUT), int(SUBJECT), properties[int(PROPERTY)] ?? -1));
      return;
    }
    if (code > 5) this.stopped(first, `it answered ${code}, which means nothing`, 0, this.facts, diagnostic(core, "Return"));
    if (code < MEASURED) {
      const fault = -code;
      const [why, kind] = ask(core, "fault_problem", this.facts.files[(fault >> 16) & 255] ?? "", fault >>> 24);
      this.stopped(first, why, fault & 0xffffff, this.facts, kind);
    }
    const shown = int(SHOWN);
    for (let at = 0; shown > 0 && at < int(shown); at += 1) {
      const entry = int(shown + 8) + at * SHOWN_EACH;
      this.taken(core.judge_shows(number, int(entry), int(entry + 8)));
    }
    if (code !== MEASURED) {
      this.taken(core.judge_decided(number, code, int(REASON), int(PLACE)));
      return;
    }
    const value = this.facts.whole ? Number(memory.getBigInt64(VALUE, true)) : memory.getFloat64(VALUE, true);
    this.taken(core.judge_measured(number, value, int(PLACE)));
  }

  /** If the core refused an answer, throw what it says about it. */
  taken(code) {
    if (code < 0) checked(ask(this.core, "judge_result", "", this.number));
  }

  stopped(thing, why, line, { files } = this.facts, code = diagnostic(this.core, "Trap")) {
    [why, code] = ask(this.core, "rule_problem", files[line >> 16] ?? "", this.number) ?? [why, code];
    const id = ask(this.core, "id_of", "", thing);
    const where = line & 0xffff ? `${files[line >> 16] ?? "the rule"}, line ${line & 0xffff}: ` : "";
    throw Object.assign(new Error(`${this.facts.id}: it stopped at ${id}: ${where}${why}`), { code });
  }
}
