// One call owns one instance, with all its maps, rules and measurements.
import { loadCore } from "./core.mjs";
import { ask, diagnostic, Measures, openMap, report, Rule } from "./rules.mjs";

async function bundled() {
  const url = new URL("./engine.wasm", import.meta.url);
  if (url.protocol === "file:") {
    const { readFile } = await import("node:fs/promises");
    return readFile(url);
  }
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Cannot load ${url} (HTTP ${response.status})`);
  return response.arrayBuffer();
}

/** Check the examples and judge a whole map. Only load modules you trust. */
export async function judge(layout, rows, modules, { profile = "", engine, recordPasses = false, recordSkips = false } = {}) {
  const core = await loadCore(engine ?? await bundled());
  const measures = [], sources = [], rules = [], refused = [];
  for (const bytes of modules) {
    try {
      const module = new WebAssembly.Module(bytes);
      if (WebAssembly.Module.customSections(module, "measures").length) {
        measures.push(new Measures(core, layout, bytes));
      } else {
        sources.push(bytes);
      }
    } catch (error) {
      refused.push(error);
    }
  }
  for (const bytes of sources) {
    let rule;
    try {
      rule = new Rule(core, layout, bytes, measures, { profile });
      const { id, trial } = rule.facts;
      const wrong = rules.some(({ facts }) => facts.id === id)
        ? [{ message: `another rule is called ${id} too. Give one of them another id`, code: diagnostic(core, "Duplicate") }]
        : rule.problems();
      if (wrong.length) refused.push({ rule: id, trial, build: rule.build, code: wrong[0].code, message: wrong.map(one => one.message).join("\n") });
      else rules.push(rule);
    } catch (error) {
      if (rule) Object.assign(error, { rule: rule.facts.id, trial: rule.facts.trial, build: rule.build });
      refused.push(error);
    }
  }
  try {
    openMap(core, layout, rows);
  } catch (error) {
    const refused = ask(core, "fatal", JSON.stringify([layout, rows, error.message]));
    if (recordSkips) { refused.skipped = []; refused.tried.skipped = []; }
    if (recordPasses) {
      refused.passed = [];
      refused.tried.passed = [];
    }
    return refused;
  }
  return report(core, rules, profile, refused, { recordPasses, recordSkips });
}
