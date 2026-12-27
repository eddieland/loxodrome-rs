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
  assert.equal(JSON.parse(result.stdout).stopped[0].rule, "post.stops");
  write("run.json", result.stdout);
  const stamp = JSON.stringify(new Date().toISOString());
  write("survey.json", read("survey.json").replace(/^\{.*?"map":/, `{"judgedAt":${stamp},"map":`));
}

const run = JSON.parse(read("run.json"));
const data = JSON.stringify({ ...JSON.parse(read("survey.json")), run }).replaceAll("<", "\\u003c");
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
