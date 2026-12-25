// Any map on any schema, judged by all of its rules and drawn. `make show` puts beside it what it loads.

import { loadCore } from "./core.mjs";
import { Measures, openMap, report, Rule } from "./rules.mjs";

const load = async (name) => {
  const response = await fetch(name);
  if (!response.ok) throw new Error(`${name} is not there`);
  return response;
};
const text = async (name) => (await load(name)).text();
const bytes = async (name) => (await load(name)).arrayBuffer();
const NS = "http://www.w3.org/2000/svg";
/** What a thing looks like: what is worse lies on top. */
const LOOKS = ["", "unknown", "info", "warning", "error"];
const [drawing, list, counts] = ["svg", "ul", "#counts"].map((name) => document.querySelector(name));

async function main() {
  const [core, layout, rows, profile] = await Promise.all([bytes("engine.wasm").then(loadCore), ...["schema.json", "map.json", "profile.toml"].map(text)]);
  const names = (await text("modules.txt")).trim().split("\n");
  const modules = await Promise.all(names.map((name) => bytes(`rules/${name}`)));
  const isRule = (one) => WebAssembly.Module.customSections(new WebAssembly.Module(one), "rule").length > 0;
  const measures = modules.filter((one) => !isRule(one)).map((one) => new Measures(core, layout, one));
  const [rules, refused] = [[], []];
  for (const one of modules.filter(isRule)) {
    try {
      const rule = new Rule(core, layout, one, measures, { profile });
      const { id, trial } = rule.facts;
      // One that does not say what its examples expect judges no map.
      const wrong = rules.some(({ facts }) => facts.id === id) ? [`another rule is called ${id} too`] : rule.check();
      if (wrong.length) refused.push({ rule: id, trial, message: wrong.join("\n") });
      else rules.push(rule);
    } catch (why) {
      refused.push(why);
    }
  }
  openMap(core, layout, rows);
  const said = report(core, rules, profile, refused);
  document.body.dataset.said = JSON.stringify(said);
  document.querySelector("h1").textContent = JSON.parse(layout).name;
  draw(JSON.parse(layout), JSON.parse(rows), said);
}

/** Links to ids that no row has: the thing that was meant does not know of them. */
function lostLinks(kindOf, all) {
  const ids = new Set(all.map(([, { id }]) => id));
  const lost = all.flatMap(([kind, row]) =>
    [kind, ...kind.is.map((name) => kindOf.get(name))].flatMap(({ properties }) => properties)
      .filter(({ link, reverse_of: turned }) => link && !turned)
      .flatMap(({ name, old_names: old }) => [name, ...old].flatMap((name) => row[name] ?? []))
      .filter((to) => !ids.has(to)).map((to) => `${row.id} to ${to}`));
  return lost.length ? [`${lost.length} times, a link leads to what is not on the map, such as from ${lost[0]}. A rule about the right one does not know of it, and can pass`] : [];
}

/** Seen from straight above the first position, with its north up: true in scale there, also at a pole and across the date line. */
function seenFrom(home) {
  const angles = (at) => [at[0], at[1]].map((ndeg) => (ndeg / 1e9) * (Math.PI / 180));
  const [lat0, lon0] = angles(home);
  return (at) => {
    const [lat, lon] = angles(at);
    const [east, south] = [
      Math.cos(lat) * Math.sin(lon - lon0),
      Math.sin(lat0) * Math.cos(lat) * Math.cos(lon - lon0) - Math.cos(lat0) * Math.sin(lat),
    ];
    const up = Math.sin(lat0) * Math.sin(lat) + Math.cos(lat0) * Math.cos(lat) * Math.cos(lon - lon0);
    const sine = Math.hypot(east, south);
    // As far away as along the ground, in thousandths of the Earth's radius.
    const stretched = 1e3 * (sine > 1e-6 || up < 0 ? Math.atan2(sine, up) / (sine || 1) : 1);
    return [east * stretched, south * stretched];
  };
}

function draw({ kinds }, rows, said) {
  const kindOf = new Map(kinds.flatMap((kind) => [kind.name, ...Object.keys(kind.old_names)].map((name) => [name, kind])));
  const all = Object.entries(rows).flatMap(([name, rows]) => (kindOf.has(name) && Array.isArray(rows) ? rows.map((row) => [kindOf.get(name), row]) : []));
  const isOnEarth = ([lat, lon]) => Math.abs(lat) <= 90e9 && Math.abs(lon) <= 180e9;
  const placed = all.filter(([{ shape }, { at }]) => shape !== "none" && at?.length && at.every(isOnEarth));
  const begins = new Map(placed.map(([, { id, at }]) => [id, at[0]]));

  const looks = new Map();
  const look = (id, one) => {
    if (LOOKS.indexOf(one) > LOOKS.indexOf(looks.get(id) ?? "")) looks.set(id, one);
  };
  const [lines, sums] = [[], []];
  for (const [told, more] of [[said, ""], [said.tried, ", on trial"]]) {
    for (const { rule, why } of told.stopped) lines.push([`stopped${more}: ${rule ?? "a file"}: ${why}`]);
    for (const { rule, subjects, measured, unit, severity, limit, at } of told.findings) {
      for (const id of subjects) look(id, severity);
      const [found, allowed] = [measured, limit.value].map((value) => `${value} ${unit}`.trim());
      lines.push([`${severity}${more}: ${rule}: ${subjects.join(", ")}: ${found}, the limit is ${allowed}`, [at.lat_ndeg, at.lon_ndeg]]);
    }
    for (const { rule, subject, reason, about } of told.gaps) {
      look(subject, "unknown");
      lines.push([`no verdict${more}: ${rule}: ${subject}: ${reason}${about ? ` (${about})` : ""}`, begins.get(subject)]);
    }
    for (const [what, count] of Object.entries(told.not_in_data)) lines.push([`no verdict${more}: ${count} times, because the map has no ${what}`]);
    sums.push(`Findings${more}: ${told.findings.length}, without a verdict: ${told.gaps.length}, rules that stopped: ${told.stopped.length}.`);
  }
  for (const { id, text } of said.problems) {
    look(id, "unknown");
    lines.push([`left out: ${id}: ${text}`, begins.get(id)]);
  }
  for (const text of lostLinks(kindOf, all)) lines.push([text]);
  for (const { rule, text } of said.notes) lines.push([`note: ${rule}: ${text}`]);
  counts.textContent = `${sums.join(" ")} Left out: ${said.problems.length}.`;

  if (placed.length) {
    const shown = seenFrom(placed[0][1].at[0]);
    // One path for all things of one shape that look the same, so that very many of them are drawn at once.
    const paths = new Map();
    let [west, north, east, south] = [Infinity, Infinity, -Infinity, -Infinity];
    for (const [{ shape }, { id, at }] of placed) {
      const spots = at.map(shown);
      for (const [x, y] of spots) [west, north, east, south] = [Math.min(west, x), Math.min(north, y), Math.max(east, x), Math.max(south, y)];
      const way = `M${spots.map((one) => one.join(" ")).join("L")}${shape === "area" ? "Z" : shape === "point" ? "h0" : ""}`;
      const name = `${shape} ${looks.get(id) ?? ""}`;
      if (!paths.has(name)) paths.set(name, []);
      paths.get(name).push(way);
    }
    // A box with almost no height shows nothing, as around one line that leads east.
    const least = Math.max(east - west, south - north) / 100 || 1e-3;
    const [wide, high] = [east - west, south - north].map((size) => Math.max(size, least) * 1.1);
    drawing.setAttribute("viewBox", [(west + east - wide) / 2, (north + south - high) / 2, wide, high].join(" "));
    const put = (name, way) => {
      const path = document.createElementNS(NS, "path");
      path.setAttribute("class", name);
      path.setAttribute("d", way);
      drawing.append(path);
      return path;
    };
    const rank = (name) => ["area", "line", "point"].indexOf(name.split(" ")[0]) * 10 + LOOKS.indexOf(name.split(" ")[1]);
    for (const name of [...paths.keys()].sort((one, other) => rank(one) - rank(other))) put(name, paths.get(name).join(""));
    let mark;
    list.onclick = ({ target }) => {
      mark?.remove();
      const at = target.dataset.at && JSON.parse(target.dataset.at);
      if (at) mark = put("at", `M${shown(at).join(" ")}h0`);
    };
  }
  list.replaceChildren(...lines.map(([text, at]) => {
    const one = document.createElement("li");
    one.textContent = text;
    if (at) one.dataset.at = JSON.stringify(at);
    return one;
  }));
}

main().catch((why) => {
  counts.textContent = `It stopped: ${why.message}`;
  throw why;
});
