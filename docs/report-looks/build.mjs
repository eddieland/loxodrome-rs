// From the repository root: node docs/report-looks/build.mjs [--judge]
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync, spawnSync } from "node:child_process";
import { strict as assert } from "node:assert";

const file = name => new URL(name, import.meta.url);
const read = name => readFileSync(file(name), "utf8").replaceAll("\r\n", "\n");
const write = (name, text) => writeFileSync(file(name), text);
const survey = JSON.parse(read("survey.json"));
if (process.argv.includes("--judge")) {
  const rules = ["post_clear", "post_near", "post_pair", "net_tested", "chute_ends", "chute_grade",
    "chute_steep", "pit_sides", "pit_size", "slide_gap", "post_passage", "post_stops"];
  for (const name of rules) {
    const ext = name === "post_stops" ? "rs" : "py";
    execFileSync("make", ["-s", "module", `rule=tests/park/rules/${name}.${ext}`], {stdio: "inherit"});
  }
  const dir = "target/try/tests/park/";
  writeFileSync(dir + "willow.json", JSON.stringify(survey.map));
  const result = spawnSync("cargo", ["run", "--locked", "-q", "--bin", "lox-judge", "--",
    "--record-passes", dir + "schema.json", dir + "willow.json",
    ...rules.map(name => dir + name + ".wasm"), "tests/park/measures/park-measures.wasm"], {encoding:"utf8"});
  // The deliberately broken park rule gives exit 1. Keep the host report intact.
  assert.equal(result.status, 1, result.stderr);
  const judged = JSON.parse(result.stdout);
  assert.deepEqual(judged.stopped.map(s => s.rule), ["post.stops"]);
  const comparisons = judged.findings.filter(f => !f.row);
  assert(comparisons.length >= 150 && new Set(comparisons.map(f => f.rule)).size >= 8);
  assert(judged.findings.some(f => f.row) && judged.gaps.length && judged.passed.length);
  assert(judged.tried.findings.length && judged.tried.passed.length);
  write("run.json", result.stdout);
  const before = JSON.stringify(survey.judgedAt);
  survey.judgedAt = new Date().toISOString();
  write("survey.json", read("survey.json").replace(before, JSON.stringify(survey.judgedAt)));
}

const run = JSON.parse(read("run.json"));
const data = JSON.stringify({ ...survey, run }).replaceAll("<", "\\u003c");
const hash = text => "'sha256-" + createHash("sha256").update(text).digest("base64") + "'";
const sources = files => files.map(read).join("\n");

function page(name, title, files) {
  const css = sources(["report.css", ...(files.includes("list.js")?["list.css"]:[]), name + ".css"]);
  const js = '"use strict";\n' + sources(["report.js", ...files, name + ".js"]);
  const policy = `default-src 'none'; base-uri 'none'; form-action 'none'; style-src ${hash(css)}; script-src ${hash(js)}`;
  write(name + ".html", `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${policy}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title} · Park inspection</title>
<style>${css}</style>
<body class="${name}">
<noscript>Enable JavaScript to read the embedded report.</noscript>
<script type="application/json" id="snapshot">${data}</script>
<script>${js}</script>
</body>
</html>
`);
}
page("table", "Findings", ["plan.js", "list.js"]);
page("map", "Map", ["plan.js", "list.js"]);
page("sheet", "Inspection sheets", ["plan.js"]);

// A small, script-free directory. Each linked file can travel alone.
const css = `:root{color-scheme:light dark;font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
body{margin:20px auto;padding:0 16px;max-width:780px}
header,footer{padding:10px 0}header{border-bottom:2px solid}
nav a{display:grid;grid-template-columns:5em 1fr;padding:12px 0;border-bottom:1px solid GrayText;text-decoration:none}
a{color:inherit;text-underline-offset:3px}b{text-decoration:underline}a:hover,a:focus-visible{background:Highlight;color:HighlightText}
footer{font-size:14px}footer a{margin-right:1em}`;
const links = [
  ["Table","Find a rule, sort by difference and inspect one plan."],
  ["Map","Find faults near each other and zoom in on a measurement."],
  ["Sheet","Print the inspection record on A4 or Letter."]
];
const esc = s => s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
write("index.html", `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src ${hash(css)}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Park inspection</title>
<style>${css}</style>
<header><strong>${esc(survey.map.corner[0].id.replaceAll("_"," "))}</strong> · <code>tests/park</code> · ${Object.keys(run.builds).length} rules · ${esc(survey.judgedAt.slice(0,16).replace("T"," "))} UTC · ${run.stopped.length?"Incomplete":"Checked"} · ${run.findings.length} findings</header>
<nav>${links.map(([name,text])=>`<a href="${name.toLowerCase()}.html"><b>${name}</b>${text}</a>`).join("\n")}</nav>
<footer><a href="run.json">Judgement (JSON)</a> <a href="survey.json">Invented survey (JSON)</a></footer>
</html>
`);
