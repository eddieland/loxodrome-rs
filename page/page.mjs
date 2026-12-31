// A small map that is judged while someone drags it. The rule is a module, built before, from any of these languages.

import { loadCore } from "./core.mjs";
import { ask, heard, openMap, Rule } from "./rules.mjs";
import { Rounds } from "./when.mjs";

const bytes = async (name) => (await fetch(name)).arrayBuffer();
const text = async (name) => (await fetch(name)).text();
const LANGUAGES = { py: "Python", rs: "Rust", ts: "TypeScript" };
const NS = "http://www.w3.org/2000/svg";

const [core, layout, source, ...modules] = await Promise.all([
  bytes("./engine.wasm").then(loadCore),
  text("./schema.json"),
  text("../example/data/playground.json"),
  ...Object.keys(LANGUAGES).map((ending) => bytes(`./swing_room.${ending}.wasm`)),
]);
const rules = modules.map((module) => new Rule(core, layout, module));
// A rule that does not say what its examples expect judges no map.
const wrong = rules.flatMap((rule) => rule.check());
if (wrong.length) throw new Error(wrong.join("\n"));
const choice = document.querySelector("select");
choice.append(...Object.values(LANGUAGES).map((name) => new Option(name)));
const [times, button, drawing] = ["#times", "button", "svg"].map((name) => document.querySelector(name));
const diagnoses = document.createElement("div");
drawing.before(diagnoses);
let rows, rounds;
let passed = new Set();
let skipped = new Map();

function start() {
  try {
    openMap(core, layout, source);
  } catch (error) {
    const refused = ask(core, "fatal", JSON.stringify([layout, source, error.message]));
    document.body.dataset.said = JSON.stringify(refused);
    times.textContent = "Map refused. " + refused.problems[0].text + ` [${refused.problems[0].code}]`;
    choice.disabled = true;
    return;
  }
  rows = JSON.parse(source);
  choice.onchange();
}

// This rule compares one swing at a time. Keep passes and skips for drawing
// without adding them to the ordinary report.
function hear(rule) {
  const result = heard(core, rule, { recordPasses: true, recordSkips: true });
  skipped = new Map(result.said?.skipped.map(({ subjects, reason }) => [subjects[0], reason]));
  passed = new Set(result.said?.passed.map(key => decodeURIComponent(key.split("/")[1])));
  return result;
}

/** The map is another one now: judge what is to be judged at once. */
function changed() {
  rounds.changed();
  draw();
}

/** Say when the rule runs and whether what is drawn is of this map. */
function tell({ rules: [{ rule, when, state, ms, moved }] }) {
  const why = moved.map((one) => ` It was ${one.from}, and took ${one.ms.toFixed(1)} ms of ${one.aim_ms}.`).join("");
  times.textContent = `${rule} is ${when}, ${state}${ms === null ? "" : `, ${ms.toFixed(1)} ms`}.${why}`;
  button.hidden = state === "up to date" || when === "batch";
}

// Fit every vertex once. Keep the scale fixed as an end moves.
let axes;
function axis(swings, index, size) {
  let low = Infinity, high = -Infinity;
  for (const { geometry } of swings) {
    for (const vertex of geometry) {
      low = Math.min(low, vertex[index]);
      high = Math.max(high, vertex[index]);
    }
  }
  const step = Math.max(100, (high - low) / (size - 80));
  const show = value => 40 + (value - low) / step;
  const read = position => {
    const pixel = Math.max(10, Math.min(size - 10, position));
    return low + Math.round((pixel - 40) * step);
  };
  return { show, read };
}

function verdict(said, id) {
  const [{ state }] = said.rules;
  if (state !== "up to date") return ["unknown", state];
  if (said.stopped.length) return ["unknown", `${said.stopped[0].why} [${said.stopped[0].code}]`];
  const about = ({ subjects }) => subjects.includes(id);
  const finding = said.findings.find(about);
  if (finding) {
    if (finding.reason) return ["fails", finding.reason];
    const { bound, measured, limit, unit } = finding;
    const prefix = bound === "lower" ? "at least " : bound === "upper" ? "at most " : "";
    return ["fails", `${prefix}${measured} of ${limit.value} ${unit} (${limit.name}${limit.comparison ? ", " + limit.comparison : ""})`];
  }
  const gap = said.gaps.find(about);
  if (gap) return ["unknown", `${gap.reason} [${gap.code}]`];
  if (skipped.has(id)) return ["unknown", skipped.get(id)];
  return passed.has(id) ? ["passes", "passes"] : ["unknown", "unknown"];
}

function draw() {
  const said = rounds.report();
  document.body.dataset.said = JSON.stringify(said);
  tell(said);
  drawing.replaceChildren();
  diagnoses.replaceChildren();
  const invalid = new Set();
  for (const { kind, row, subjects, detail } of said.findings) {
    if (kind !== "swing") continue;
    // A named row may have been edited on its own. Anonymous rows
    // still have their original row numbers.
    invalid.add(subjects[0] ?? row);
    const message = document.createElement("p");
    message.textContent = detail;
    diagnoses.append(message);
  }
  const swings = (rows.swing ?? []).filter((swing, i) => !invalid.has(i + 1) && !invalid.has(swing.id));
  if (!swings.length) return;
  axes ??= [axis(swings, 0, drawing.clientWidth), axis(swings, 1, drawing.clientHeight)];
  const [x, y] = axes;
  for (const swing of swings) {
    const [look, why] = verdict(said, swing.id);
    const points = swing.geometry.map(([lon, lat]) => [x.show(lon), y.show(lat)]);
    const put = (name, values, inside = "") => {
      const one = document.createElementNS(NS, name);
      for (const [key, value] of Object.entries(values)) one.setAttribute(key, value);
      one.textContent = inside;
      drawing.append(one);
      return one;
    };
    for (let i = 1; i < points.length; i++) {
      const [x1, y1] = points[i - 1], [x2, y2] = points[i];
      put("line", { x1, y1, x2, y2, class: look });
    }
    const [left, top] = points[0];
    const anchor = left > drawing.clientWidth / 2 ? "end" : "start";
    put("text", { x: left, y: top - 8, "text-anchor": anchor }, `${swing.id}: ${why}`);
    const [cx, cy] = points.at(-1);
    const end = put("circle", { cx, cy, r: 6, "data-id": swing.id });
    end.onpointerdown = start => {
      const last = swing.geometry.at(-1);
      const [lon, lat] = last;
      drawing.setPointerCapture(start.pointerId);
      drawing.onpointermove = ({ clientX, clientY }) => {
        const box = drawing.getBoundingClientRect();
        const nextX = clientX === start.clientX ? lon : x.read(clientX - box.left);
        const nextY = clientY === start.clientY ? lat : y.read(clientY - box.top);
        const previous = swing.geometry.at(-2);
        if (nextX === previous[0] && nextY === previous[1]) return;
        last[0] = nextX;
        last[1] = nextY;
        ask(core, "edit", JSON.stringify({ crs: rows.crs, units: rows.units, swing: [swing] }));
        changed();
      };
      drawing.onlostpointercapture = () => (drawing.onpointermove = null);
    };
  }
}
button.onclick = () => {
  rounds.ask();
  draw();
};
choice.onchange = () => {
  rounds?.opened();
  rounds = new Rounds(core, [rules[choice.selectedIndex]], { show: draw, hear });
  changed();
};
start();
