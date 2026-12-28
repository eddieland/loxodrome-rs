// A small map that is judged while someone drags it. The rule is a module, built before, from any of these languages.

import { loadCore } from "./core.mjs";
import { openMap, Rule } from "./rules.mjs";
import { Rounds } from "./when.mjs";

const bytes = async (name) => (await fetch(name)).arrayBuffer();
const text = async (name) => (await fetch(name)).text();
const LANGUAGES = { py: "Python", rs: "Rust", ts: "TypeScript" };
const NS = "http://www.w3.org/2000/svg";

const [core, layout, rows, ...modules] = await Promise.all([
  bytes("./engine.wasm").then(loadCore),
  text("./schema.json"),
  text("../example/data/playground.json").then(JSON.parse),
  ...Object.keys(LANGUAGES).map((ending) => bytes(`./swing_room.${ending}.wasm`)),
]);
const rules = modules.map((module) => new Rule(core, layout, module));
// A rule that does not say what its examples expect judges no map.
const wrong = rules.flatMap((rule) => rule.check());
if (wrong.length) throw new Error(wrong.join("\n"));
const choice = document.querySelector("select");
choice.append(...Object.values(LANGUAGES).map((name) => new Option(name)));
const [times, ask] = ["#times", "button"].map((name) => document.querySelector(name));
let map = null;
let rounds;

/** The map is another one now: judge what is to be judged at once. */
function changed() {
  if (map !== null) core.drop_map(map);
  map = openMap(core, layout, JSON.stringify(rows));
  rounds.changed();
  draw();
}

/** Say when the rule runs and whether what is drawn is of this map. */
function tell({ rules: [{ rule, when, state, ms, moved }] }) {
  const why = moved.map((one) => ` It was ${one.from}, and took ${one.ms.toFixed(1)} ms of ${one.aim_ms}.`).join("");
  times.textContent = `${rule} is ${when}, ${state}${ms === null ? "" : `, ${ms.toFixed(1)} ms`}.${why}`;
  ask.hidden = state === "up to date" || when === "batch";
}

const drawing = document.querySelector("svg");
const [lon0, lat0] = rows.swing[0].geometry[0];
const PER_UNIT = 100;
const shown = ([lon, lat]) => [40 + (lon - lon0) / PER_UNIT, 40 + (lat - lat0) / (2 * PER_UNIT)];

function draw() {
  const said = rounds.report();
  tell(said);
  drawing.replaceChildren();
  for (const swing of rows.swing) {
    const finding = said.findings.find(({ key }) => key === `swing.room/${swing.id}`);
    const gap = said.gaps.find(({ subjects }) => subjects.includes(swing.id));
    const [stopped] = said.stopped;
    const isOld = said.rules[0].state !== "up to date";
    const verdict = isOld ? "unknown" : finding ? "fails" : gap || stopped ? "unknown" : "passes";
    const [[x1, y1], [x2, y2]] = swing.geometry.map(shown);
    const put = (name, values, inside = "") => {
      const one = document.createElementNS(NS, name);
      for (const [key, value] of Object.entries(values)) one.setAttribute(key, value);
      one.textContent = inside;
      drawing.append(one);
      return one;
    };
    put("line", { x1, y1, x2, y2, class: verdict });
    const bound = finding?.bound === "lower" ? "at least " : finding?.bound === "upper" ? "at most " : "";
    const why = finding ? `${bound}${finding.measured} of ${finding.limit.value} ${finding.unit} (${finding.limit.name}${finding.limit.comparison ? ", " + finding.limit.comparison : ""})` : gap ? gap.reason : stopped ? stopped.why : isOld ? said.rules[0].state : "passes";
    put("text", { x: x1, y: y1 - 8 }, `${swing.id}: ${why}`);
    const end = put("circle", { cx: x2, cy: y2, r: 6, "data-id": swing.id });
    end.onpointerdown = () => {
      drawing.onpointermove = ({ clientX }) => {
        const x = clientX - drawing.getBoundingClientRect().left;
        swing.geometry[1][0] = Math.max(swing.geometry[0][0] + PER_UNIT, Math.round((x - 40) * PER_UNIT) + lon0);
        changed();
      };
      drawing.onpointerup = () => (drawing.onpointermove = null);
    };
  }
  document.body.dataset.said = JSON.stringify(said);
}
ask.onclick = () => {
  rounds.ask();
  draw();
};
choice.onchange = () => {
  rounds?.opened();
  rounds = new Rounds(core, [rules[choice.selectedIndex]], { show: draw });
  changed();
};
choice.onchange();
