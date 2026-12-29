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

function start() {
  try {
    openMap(core, layout, source);
  } catch (error) {
    const refused = ask(core, "fatal", JSON.stringify([layout, source, error.message]));
    document.body.dataset.said = JSON.stringify(refused);
    times.textContent = "Map refused. " + refused.problems[0].text;
    choice.disabled = true;
    return;
  }
  rows = JSON.parse(source);
  choice.onchange();
}

// This rule compares one swing at a time. Keep its passes for drawing
// without adding them to the ordinary report.
function hear(rule) {
  const result = heard(core, rule, { recordPasses: true });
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

const PER_UNIT = 100;

function verdict(said, id) {
  const [{ state }] = said.rules;
  if (state !== "up to date") return ["unknown", state];
  if (said.stopped.length) return ["unknown", said.stopped[0].why];
  const about = ({ subjects }) => subjects.includes(id);
  const finding = said.findings.find(about);
  if (finding) {
    const { bound, measured, limit, unit } = finding;
    const prefix = bound === "lower" ? "at least " : bound === "upper" ? "at most " : "";
    return ["fails", `${prefix}${measured} of ${limit.value} ${unit} (${limit.name}${limit.comparison ? ", " + limit.comparison : ""})`];
  }
  const gap = said.gaps.find(about);
  if (gap) return ["unknown", gap.reason];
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
  const [lon0, lat0] = swings[0].geometry[0];
  const shown = ([lon, lat]) => [40 + (lon - lon0) / PER_UNIT, 40 + (lat - lat0) / (2 * PER_UNIT)];
  for (const swing of swings) {
    const [look, why] = verdict(said, swing.id);
    const [[x1, y1], [x2, y2]] = swing.geometry.map(shown);
    const put = (name, values, inside = "") => {
      const one = document.createElementNS(NS, name);
      for (const [key, value] of Object.entries(values)) one.setAttribute(key, value);
      one.textContent = inside;
      drawing.append(one);
      return one;
    };
    put("line", { x1, y1, x2, y2, class: look });
    put("text", { x: x1, y: y1 - 8 }, `${swing.id}: ${why}`);
    const end = put("circle", { cx: x2, cy: y2, r: 6, "data-id": swing.id });
    end.onpointerdown = () => {
      drawing.onpointermove = ({ clientX }) => {
        const x = clientX - drawing.getBoundingClientRect().left;
        swing.geometry[1][0] = Math.max(swing.geometry[0][0] + PER_UNIT, Math.round((x - 40) * PER_UNIT) + lon0);
        ask(core, "edit", JSON.stringify({ crs: rows.crs, units: rows.units, swing: [swing] }));
        changed();
      };
      drawing.onpointerup = () => (drawing.onpointermove = null);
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
