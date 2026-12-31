// Any map on any schema, judged by all of its rules and drawn. `make show` puts beside it what it loads.

import { judge } from "./index.mjs";
import { describeLimit } from "./rules.mjs";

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
  const [layout, rows, profile] = await Promise.all(["schema.json", "map.json", "profile.toml"].map(text));
  const names = (await text("modules.txt")).trim().split("\n");
  const modules = await Promise.all(names.map((name) => bytes(`rules/${name}`)));
  const said = await judge(layout, rows, modules, { profile });
  document.body.dataset.said = JSON.stringify(said);
  document.querySelector("h1").textContent = JSON.parse(layout).name;
  if (said.problems[0]?.fatal) {
    counts.textContent = "Map refused. " + said.problems[0].text + ` [${said.problems[0].code}]`;
    return;
  }
  draw(JSON.parse(layout), JSON.parse(rows), said);
}

/** Seen from straight above the first position, with its north up: true in scale there, also at a pole and across the date line. */
function seenFrom(home) {
  const angles = (at) => [at[0], at[1]].map((ndeg) => (ndeg / 1e9) * (Math.PI / 180));
  const [lon0, lat0] = angles(home);
  return (at) => {
    const [lon, lat] = angles(at);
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
  const kindOf = new Map(kinds.map(kind => [kind.name, kind]));
  const skipped = new Set(said.findings.filter(f=>f.row && f.rule !== "schema.invalid_unit").flatMap(f=>f.subjects));
  const placed = [];
  for (const [name, table] of Object.entries(rows)) {
    const kind = kindOf.get(name);
    if (!kind || !Array.isArray(table)) continue;
    const column = [kind, ...kind.is.map(base=>kindOf.get(base))].flatMap(k=>k.properties)
      .find(p=>!p.link && ["point","line","line_z","line_maybe_z","polygon"].includes(p.type));
    if (!column) continue;
    const shape = column.type === "point" ? "point" : column.type === "polygon" ? "area" : "line";
    for (const row of table) {
      if (typeof row?.id !== "string" || skipped.has(row.id)) continue;
      const plan = row[column.name];
      if (!plan) continue;
      placed.push([{shape}, {id: row.id, vertices: shape === "point" ? [plan] : plan.shell ?? plan}]);
    }
  }
  const begins = new Map(placed.map(([, { id, vertices }]) => [id, vertices[0]]));

  const looks = new Map();
  const look = (id, one) => {
    if (LOOKS.indexOf(one) > LOOKS.indexOf(looks.get(id) ?? "")) looks.set(id, one);
  };
  const [lines, sums] = [[], []];
  for (const [table, rules] of Object.entries(said.missing_tables ?? {})) {
    lines.push([`The ${table} table is absent from the map. Supply it or write "${table}": [] if it is empty. Affected rules include ${rules.join(", ")}.`]);
  }
  for (const [told, more] of [[said, ""], [said.tried, ", on trial"]]) {
    for (const { rule, why, code } of told.stopped) lines.push([`stopped${more}: ${rule ?? "a file"}: ${why} [${code}]`]);
    for (const { rule, subjects, measured, bound, unit, severity, limit, at, detail, reason, no_place } of told.findings) {
      for (const id of subjects) look(id, severity);
      if (detail) {
        lines.push([`${severity}: ${rule}: ${subjects.join(", ")}: ${detail}`, at && [at.lon_ndeg,at.lat_ndeg]]);
        continue;
      }
      if (reason) {
        lines.push([`${severity}${more}: ${rule}: ${subjects.join(", ")}: ${reason}`, at && [at.lon_ndeg, at.lat_ndeg]]);
        continue;
      }
      const [found, allowed] = [measured, limit.value].map((value) => `${value} ${unit}`.trim());
      const prefix = bound === "lower" ? "at least " : bound === "upper" ? "at most " : "";
      const what = limit.certain ? "the limit" : "a possible limit";
      lines.push([`${severity}${more}: ${rule}: ${subjects.join(", ")}: ${no_place ? "no place: " : ""}${prefix}${found}, ${what} is ${describeLimit(limit, allowed)}`, at && [at.lon_ndeg, at.lat_ndeg]]);
    }
    for (const { key, reason } of told.skipped ?? []) lines.push([`skipped${more}: ${key}: ${reason}`]);
    for (const { rule, subjects, reason, about, code } of told.gaps) {
      for (const id of subjects) look(id, "unknown");
      lines.push([`no verdict${more}: ${rule}: ${subjects.join(", ")}: ${reason}${about ? ` (${about})` : ""} [${code}]`, begins.get(subjects[0])]);
    }
    for (const [what, count] of Object.entries(told.not_in_data)) lines.push([`no verdict${more}: ${count} times, because the map has no ${what} [${told.not_in_data_code}]`]);
    sums.push(`Findings${more}: ${told.findings.length}, without a verdict: ${told.gaps.length}, rules that stopped: ${told.stopped.length}.`);
  }
  for (const { rule, text } of said.notes) lines.push([`note: ${rule}: ${text}`]);
  counts.textContent = sums.join(" ");
  for (const [id, build] of Object.entries(said.builds ?? {})) {
    const label = document.createElement("small");
    label.textContent = ` ${id} v${build.version} · ${build.module}`;
    counts.append(label);
  }

  if (placed.length) {
    const shown = seenFrom(placed[0][1].vertices[0]);
    // One path for all things of one shape that look the same, so that very many of them are drawn at once.
    const paths = new Map();
    let [west, north, east, south] = [Infinity, Infinity, -Infinity, -Infinity];
    for (const [{ shape }, { id, vertices }] of placed) {
      const spots = vertices.map(shown);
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
