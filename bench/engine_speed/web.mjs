// The page host as a program that run.py can time: node bench/engine_speed/web.mjs ENGINE RULES.mjs --timings --jobs 1 SCHEMA MAP MODULE...
// ENGINE is the WebAssembly of the engine and RULES.mjs the page/rules.mjs of the same commit. There is one worker.
import { readFileSync, writeSync } from "node:fs";
import { resolve } from "node:path";
import { loadCore } from "../../page/core.mjs";

// A map can be longer than the longest string, so bytes go to the engine as they are.
const { encode } = TextEncoder.prototype;
TextEncoder.prototype.encode = function (text) {
  return text instanceof Uint8Array ? text : encode.call(this, text);
};

const [engine, host, ...words] = process.argv.slice(2);
const files = [];
while (words.length) {
  const word = words.shift();
  if (word === "--jobs") words.shift();
  else if (!word.startsWith("--")) files.push(word);
}
const [schema, rows, ...modules] = files;
const { Rule, openMap, report } = await import(resolve(host));

const say = (stage, start, rule = null) => {
  const wall_s = (performance.now() - start) / 1000;
  const peak_kib = process.resourceUsage().maxRSS;
  writeSync(2, `${JSON.stringify({ stage, rule, wall_s, cpu_s: wall_s, peak_kib })}\n`);
};
let start = performance.now();
const core = await loadCore(readFileSync(engine));
const text = readFileSync(schema, "utf8");
const rules = modules.map((file) => new Rule(core, text, readFileSync(file)));
say("modules", start);
start = performance.now();
openMap(core, text, readFileSync(rows));
say("map", start);
for (const rule of rules) {
  const { all } = rule;
  rule.all = function (options) {
    const from = performance.now();
    try {
      return all.call(this, options);
    } finally {
      say("judge", from, this.facts.id);
    }
  };
}
start = performance.now();
const said = report(core, rules);
say("report", start);
// Time without a rule is no gain, so run.py has to hear of it.
const stopped = [...said.stopped, ...said.tried.stopped];
if (stopped.length) {
  writeSync(2, `${JSON.stringify(stopped)}\n`);
  process.exit(5);
}
const out = Buffer.from(JSON.stringify(said));
for (let at = 0; at < out.length;) at += writeSync(1, out, at);
