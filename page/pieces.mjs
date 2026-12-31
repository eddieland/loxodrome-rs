// Compiled rules from any language, with page/pieces.wasm. All state needed
// by another process is ordinary JSON. The row strings must stay intact.
import { Measures, Rule, ask, diagnostic, together } from "./rules.mjs";

export class Pieces {
  #inputs = [];
  #recordPasses;
  #recordSkips;
  get inputs() { return structuredClone(this.#inputs); }

  constructor(core, layout, modules, { profile = "", files = {}, times = {}, recordPasses = false, recordSkips = false } = {}) {
    this.#recordPasses = recordPasses;
    this.#recordSkips = recordSkips;
    if (!core.inspect) throw new Error("load page/pieces.wasm for this host");
    const link = (word) => (thing, property, ...rest) => {
      core.piece_link(property);
      return word(thing, property, ...rest);
    };
    this.core = { ...core, incoming: link(core.incoming), link_count: link(core.link_count), link_at: link(core.link_at), links_to: link(core.links_to) };
    this.layout = layout;
    this.profile = profile;
    this.measures = [];
    this.rules = [];
    const inspect = (bytes) => {
      const [ok, info] = JSON.parse(core.inspect(bytes));
      if (!ok) throw new Error(info);
      return info;
    };
    const parts = [], rules = [];
    try {
      for (const bytes of modules) {
        const mod = new WebAssembly.Module(bytes);
        if (WebAssembly.Module.customSections(mod, "measures").length) {
          this.measures.push(new Measures(this.core, layout, bytes));
          parts.push(inspect(bytes));
        } else {
          const sections = WebAssembly.Module.customSections(mod, "rule");
          if (!sections.length) throw new Error("expected a rule or measurements");
          if (sections.length > 1) throw new Error("the rule section appears twice");
          rules.push([bytes, JSON.parse(new TextDecoder().decode(sections[0])).rule.id]);
        }
      }
      for (const [bytes, id] of rules) {
        this.call("check");
        const file = files[id] ?? "";
        const rule = new Rule(this.core, layout, bytes, this.measures, { profile, file });
        this.rules.push(rule);
        const inputs = this.call("inputs", [inspect(bytes), parts, file, profile, times[id] ?? 1], rule);
        if (recordSkips) inputs.record_skips = true;
        if (recordPasses) inputs.record_passes = true;
        const wrong = rule.check();
        if (wrong.length) throw new Error(wrong.join("\n"));
        this.call("begin", inputs, rule);
        this.#inputs.push(inputs);
      }
    } catch (error) {
      this.close();
      throw error;
    }
  }

  call(operation, args = null, rule) {
    return ask(this.core, "piece_" + operation, JSON.stringify(args), rule?.number);
  }

  cut(rows, cuts, maxRows = 4096, owners = {}) {
    return this.call("cut", [this.layout, rows, this.#inputs, cuts, maxRows, owners]);
  }

  work(piece, rows) {
    const before = this.core.selected();
    const { map, todo, receipt } = this.call("prepare", [this.layout, this.#inputs, piece, rows]);
    try {
      let current, stopped;
      for (const [i, first] of todo) {
        const job = piece.jobs[i];
        const rule = this.rules[job.rule], inputs = this.#inputs[job.rule];
        try {
          if (current !== rule) {
            current = rule;
            stopped = null;
            this.call("begin", inputs, rule);
            rule.start();
          }
          if (!stopped) {
            const count = this.core.judge_begin(rule.number, first);
            for (let at = 0; at < count; at++) {
              const other = this.core.judge_at(rule.number, first, at);
              if (other !== -2) rule.one(first, other);
            }
          }
        } catch (error) {
          stopped = [error.message || String(error), error.code ?? diagnostic(this.core, "Start")];
        }
        const answer = this.call("finish_diagnostic", [inputs, job, piece.tag, stopped], rule);
        stopped = answer.stopped && [answer.stopped, answer.stop_code];
        receipt.answers.push(answer);
      }
      return receipt;
    } finally {
      this.core.drop_map(map);
      this.core.select(before);
    }
  }

  join(plan, replies) {
    const numbers = this.rules.map((rule) => rule.number);
    const { jobs, heard, findings, missing_tables } = this.call("merge", [numbers, this.#inputs, plan, replies]);
    const builds = new Map(this.rules.map(rule => [rule.facts.id, rule.build]));
    for (const one of heard) one.build = builds.get(one.id);
    const checks = this.call("validation", [this.profile, findings]);
    return { jobs, report: together(this.core, heard, [], this.profile, { ...checks, missing_tables }, this.#recordPasses, this.#recordSkips) };
  }

  close() {
    for (const part of [...this.rules.splice(0), ...this.measures.splice(0)]) part.close();
  }
}
