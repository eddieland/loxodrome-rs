// Write the crowded park of bench/maps.mjs, or give the rows of a map another order. Everything stays invented.
//
//   node bench/engine_speed/order.mjs crowded COUNT OUT.json          COUNT groups of six rows, eight times as dense
//   node bench/engine_speed/order.mjs place|random|worst IN.json OUT.json
//
// `place` follows a space-filling curve in each table. `worst` takes the same curve in steps of half its length, then of
// a quarter and so on, so that two rows in a row are never near each other. The tables keep their order.
import { closeSync, openSync, readFileSync, writeSync } from "node:fs";
import { draw } from "../maps.mjs";

const [what, given, out] = process.argv.slice(2);
const TABLES = ["net", "slide", "post", "chute", "pit", "path", "sign", "verge", "corner", "property"];
// Rows link to a table by the same word, but never with a list.
const TABLE = new RegExp(`,"(${TABLES.join("|")})":\\[`);

function save(map) {
  const file = openSync(out, "w");
  const { crs, units, ...tables } = map;
  writeSync(file, `{"crs":${JSON.stringify(crs)},"units":${JSON.stringify(units)}`);
  for (const [kind, rows] of Object.entries(tables)) {
    writeSync(file, `,"${kind}":[`);
    for (let i = 0; i < rows.length; i += 4096) {
      writeSync(file, (i ? ",\n" : "") + rows.slice(i, i + 4096).map((row) => JSON.stringify(row)).join(",\n"));
    }
    writeSync(file, "]");
  }
  writeSync(file, "}\n");
  closeSync(file);
}

/** The groups of draw() lie 33 m by 166 m apart. Bring them to 8 m by 83 m, so that their lines run through each other. */
function crowded(count) {
  const { rows } = draw(42, count);
  const move = (point, i) => {
    point[0] -= (i % 32) * 1000000;
    point[1] -= Math.floor(i / 32) * 225000;
  };
  // The posts are positions of the slides, the same arrays, so they move along.
  const walk = (list, i) => {
    if (typeof list[0] === "number") move(list, i);
    else for (const one of list) walk(one, i);
  };
  for (const kind of ["net", "slide", "chute", "pit"]) {
    for (const row of rows[kind]) walk(row.geometry.shell ?? row.geometry, Number(row.id.slice(1)));
  }
  for (const kind of TABLES) rows[kind] ??= [];
  return rows;
}

/** One number along a Hilbert curve over 2^16 by 2^16 squares. */
function hilbert(x, y) {
  let d = 0;
  for (let s = 32768; s > 0; s /= 2) {
    const [rx, ry] = [Number((x & s) > 0), Number((y & s) > 0)];
    d += s * s * ((3 * rx) ^ ry);
    if (!ry) {
      if (rx) [x, y] = [65535 - x, 65535 - y];
      [x, y] = [y, x];
    }
  }
  return d;
}

function reorder(map) {
  let seed = 7;
  const pick = (n) => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return Math.floor(seed * n / 2 ** 32);
  };
  const first = ({ geometry }) => {
    let at = geometry?.shell ?? geometry ?? [0, 0];
    while (typeof at[0] !== "number") at = at[0];
    return at;
  };
  const drawn = Object.values(map).filter(Array.isArray).flat().filter((row) => row.geometry).map(first);
  const [low, high] = [Math.min, Math.max].map((of) => [0, 1].map((k) => drawn.reduce((m, p) => of(m, p[k]), drawn[0][k])));
  const at = (row) => hilbert(...first(row).map((v, k) => Math.floor((v - low[k]) / (high[k] - low[k] + 1) * 65536)));
  for (const [kind, rows] of Object.entries(map)) {
    if (!Array.isArray(rows)) continue;
    if (what === "random") {
      for (let i = rows.length - 1; i > 0; i--) {
        const j = pick(i + 1);
        [rows[i], rows[j]] = [rows[j], rows[i]];
      }
      continue;
    }
    const along = rows.map((row) => [at(row), row]).sort((a, b) => a[0] - b[0]).map(([, row]) => row);
    if (what === "place") {
      map[kind] = along;
      continue;
    }
    const bits = Math.ceil(Math.log2(rows.length || 1));
    map[kind] = [];
    for (let i = 0; i < 2 ** bits; i++) {
      let j = 0;
      for (let b = 0; b < bits; b++) if (i & (1 << b)) j += 2 ** (bits - 1 - b);
      if (j < rows.length) map[kind].push(along[j]);
    }
  }
  return map;
}

function read(file) {
  // Longer than one string may be: read each line of a table by itself.
  const map = {};
  let rows;
  for (const line of lines(file)) {
    const text = line.endsWith(",") ? line.slice(0, -1) : line;
    const parts = text.split(TABLE);
    if (parts[0].startsWith('{"crs"')) Object.assign(map, JSON.parse(parts[0] + "}"));
    else if (parts[0]) add(rows, parts[0]);
    for (let i = 1; i < parts.length; i += 2) {
      rows = map[parts[i]] = [];
      add(rows, parts[i + 1]);
    }
  }
  return map;
}

function add(rows, text) {
  const row = text.replace(/\]\}?$/, (end) => (balanced(text, end) ? "" : end));
  if (row) rows.push(JSON.parse(row));
}

/** Whether what a line ends with closes its table and not a row. */
const balanced = (text, end) => {
  let deep = 0;
  for (const c of text.slice(0, -end.length)) deep += c === "{" || c === "[" ? 1 : c === "}" || c === "]" ? -1 : 0;
  return deep === 0;
};

function* lines(file) {
  const bytes = readFileSync(file);
  for (let start = 0; start < bytes.length;) {
    let end = bytes.indexOf(10, start);
    if (end < 0) end = bytes.length;
    yield bytes.toString("utf8", start, end);
    start = end + 1;
  }
}

save(what === "crowded" ? crowded(Number(given)) : reorder(read(given)));
