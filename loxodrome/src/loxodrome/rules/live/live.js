"use strict";
const byId = id => document.getElementById(id);
const create = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const div = cls => create("div", null, cls);
const filename = path => path.split("/").pop();
const count = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");
const title = text => text[0].toUpperCase() + text.slice(1);
const detail = byId("detail");
let snapshot, selected = 0, evidence, position, request, heartbeat = performance.now();

function state(value, message) {
  document.body.dataset.state = value;
  byId("state").textContent = message;
}

function stopRequest() {
  request?.abort();
  if (detail.dataset.status === "pending") {
    detail.dataset.status = "unknown";
    detail.replaceChildren(create("p", "Old answer. This decision was interrupted.", "hint"));
  }
}

function disconnected() {
  stopRequest();
  state("offline", snapshot?.edition ? "Old answer · disconnected" : "Disconnected");
}

const stream = new EventSource("events");
stream.onerror = disconnected;
stream.addEventListener("tick", () => {
  heartbeat = performance.now();
  if (document.body.dataset.state === "offline" && stream.readyState === EventSource.OPEN) {
    // Ask for an entire snapshot again, even if the missed signal was just a heartbeat.
    location.reload();
  }
});
setInterval(() => {
  if (performance.now() - heartbeat > 3500) disconnected();
}, 1000);
window.addEventListener("pagehide", disconnected);

stream.onmessage = message => {
  heartbeat = performance.now();
  const next = JSON.parse(message.data);
  if (snapshot && next.version < snapshot.version) return;
  stopRequest();
  const prior = snapshot;
  snapshot = next;
  byId("file").textContent = next.file;
  document.title = filename(next.file) + " · Loxodrome";
  const problem = byId("error");
  problem.hidden = !next.error;
  if (next.error) {
    const [heading, ...lines] = next.error.split("\n");
    problem.replaceChildren(create("h3", heading), create("pre", lines.join("\n")));
  }
  if (next.state !== "ready") {
    const text = next.state === "error" ? "check failed" : "checking…";
    state(next.state, next.edition ? "Old answer · " + text : title(text));
    if (!next.edition) {
      byId("key").textContent = next.error ? "No good answer yet" : "Building the rule…";
      return;
    }
    if (prior?.edition === next.edition) return;
  } else state("ready", "Watching");
  selected = Math.max(0, next.changes.findIndex(c => c.key === prior?.changes[selected]?.key));
  const counts = byId("counts");
  counts.replaceChildren(create("code", next.map), create("span", count(next.examples, "example") + " passed"),
    create("span", count(next.findings, "finding") + " · " + count(next.gaps, "gap")));
  if (Object.keys(next.missing).length)
    counts.append(create("span", "Missing tables · " + Object.keys(next.missing).join(", "), "warn"));
  if (next.skipped) counts.append(create("span", next.skipped + " outside the data", "warn"));
  choose(selected);
};

function arrows(prev, next, noun, move, i, length) {
  const nav = create("nav");
  for (const delta of [-1, 1]) {
    const button = create("button", delta < 0 ? prev : next);
    button.setAttribute("aria-label", (delta < 0 ? "Previous " : "Next ") + noun);
    button.disabled = i + delta < 0 || i + delta >= length;
    button.onclick = () => { if (noun === "decision" || document.body.dataset.state === "ready") move(i + delta); };
    nav.append(button);
  }
  return nav;
}

function list() {
  const {changes} = snapshot;
  const row = div("row");
  row.append(create("h2", count(changes.length, "change")));
  const box = byId("changes");
  box.replaceChildren(row);
  if (!changes.length) return;
  row.append(arrows("↑", "↓", "change", choose, selected, changes.length));
  const totals = ["new", "gone", "moved", "changed"].map(name => {
    const n = changes.filter(c => c.change === name).length;
    return n || name === "new" || name === "gone" ? n + " " + name : "";
  }).filter(Boolean);
  row.insertBefore(create("p", totals.join(" · "), "sub"), row.lastChild);
  const items = div("list");
  // A single save can affect the whole map. Keep the focused window small.
  const start = Math.max(0, Math.min(changes.length - 100, selected - 50));
  for (let i = start; i < Math.min(changes.length, start + 100); i++) {
    const entry = changes[i];
    const button = create("button", null, "item");
    button.setAttribute("aria-current", String(i === selected));
    const label = (entry.change === "gone" ? title(entry.kind) + " gone" : title(entry.change) + " " + entry.kind) + (entry.trial ? " · trial" : "");
    button.append(create("b", entry.key), create("small", label));
    button.onclick = () => { if (document.body.dataset.state === "ready") choose(i); };
    items.append(button);
  }
  box.append(items);
  if (changes.length > 100) box.append(create("p", (selected + 1) + " of " + changes.length, "hint"));
  items.querySelector("[aria-current=true]").scrollIntoView({block: "nearest", inline: "nearest"});
}

async function choose(index, repeating = false) {
  if (index < 0 || !snapshot || index >= Math.max(snapshot.changes.length, 1)) return;
  request?.abort();
  selected = index;
  evidence = null;
  detail.removeAttribute("data-status");
  list();
  const change = snapshot.changes[index];
  byId("key").textContent = change?.key ?? snapshot.rule;
  if (!change) {
    detail.replaceChildren(create("p", snapshot.baseline
      ? "First run complete. Save " + filename(snapshot.file) + " to compare verdicts."
      : "No findings or gaps changed since the last good save."));
    return;
  }
  const current = new AbortController();
  request = current;
  detail.dataset.status = "pending";
  detail.replaceChildren(create("p", "Checking both decisions…", "hint"));
  try {
    if (repeating) {
      await new Promise(resolve => setTimeout(resolve, 55));
      if (current.signal.aborted) return;
    }
    const response = await fetch("detail/" + snapshot.version + "/" + index, {signal: current.signal});
    if (!response.ok) throw Error();
    const data = await response.json();
    if (current.signal.aborted || request !== current) return;
    if (data.status !== "different") {
      uncertain(change, data.reason);
      return;
    }
    evidence = data;
    step(data.first);
  } catch {
    if (!current.signal.aborted) uncertain(change, "The decision is unavailable for this save.");
  }
}

function uncertain(change, why) {
  detail.dataset.status = "unknown";
  detail.replaceChildren(create("p", "Cannot tell · " + why, "warn"));
  for (const name of ["before", "after"]) {
    const item = change[name];
    if (!item) continue;
    let text = item.reason || item.detail;
    if (!text && item.measured != null) text = item.measured + " " + item.unit + " · limit " + item.limit.value + " " + item.unit;
    detail.append(create("p", title(name) + " · " + (text || change.kind)));
  }
}

function step(index) {
  if (!evidence || !evidence.steps[index]) return;
  position = index;
  const chosen = evidence.steps[index];
  const controls = div("row controls");
  const first = index === evidence.first;
  controls.append(create("h3", "Decision " + (index + 1) + " of " + evidence.steps.length),
    create("span", first ? "First difference" : title(chosen.kind), first ? "first" : "where"));
  if (!first) {
    const back = create("button", "First difference", "jump");
    back.onclick = () => step(evidence.first);
    controls.append(back);
  }
  controls.append(arrows("←", "→", "decision", step, index, evidence.steps.length));
  const pair = div("pair");
  const bottom = div("bottom");
  const readings = div();
  readings.append(create("h3", "Reading and limit"));
  for (const name of ["before", "after"]) {
    pair.append(snippet(name, chosen[name]));
    readings.append(reading(name, evidence[name]));
  }
  const scene = div();
  scene.id = "scene";
  scene.append(create("h3", "Map context"));
  bottom.append(readings, scene);
  detail.replaceChildren(create("p", evidence.reason, "reason"), controls, pair, bottom);
  plan(scene, evidence.things, chosen.after);
  detail.dataset.status = "different";
}

function snippet(name, event) {
  const side = div();
  side.id = name;
  const caption = div("caption");
  caption.append(create("span", title(name)));
  side.append(caption);
  if (!event) {
    side.append(create("p", "No matching step.", "hint"));
    return side;
  }
  if (event.line) {
    const source = create("code", filename(event.file) + ":" + event.line);
    source.title = event.file;
    caption.append(source);
    const snippet = create("pre", null, "snippet");
    event.lines.forEach((text, i) => {
      const number = Math.max(1, event.line - 1) + i;
      const row = create(number === event.line ? "mark" : "span", null, "line");
      row.append(create("b", number), create("span", text));
      snippet.append(row);
    });
    side.append(snippet);
  } else side.append(create("p", "Source line uncertain.", "hint"));
  const label = event.near && event.radius != null
    ? "Within " + event.radius + " mm · " + (event.near.join(", ") || "none")
    : event.label;
  side.append(create("p", label, "event"));
  return side;
}

function reading(name, data) {
  const block = div("reading");
  const caption = div("caption");
  const tone = data.status === "Pass" ? "pass" : data.status === "Finding" ? "bad" : "";
  caption.append(create("span", title(name)), create("span", data.status, tone));
  block.append(caption);
  for (const limit of data.limits) {
    const value = create("p", limit.reading + " ", "value");
    value.append(create("span", limit.condition + " · " + limit.mode));
    block.append(value);
  }
  if (data.summary !== data.status + ".") block.append(create("p", data.summary, "summary"));
  return block;
}

function plan(scene, things, event) {
  if (!things.length) {
    scene.append(create("p", "No verified geometry for this comparison.", "hint"));
    return;
  }
  const svg = (tag, attrs) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, val] of Object.entries(attrs)) el.setAttribute(name, val);
    return el;
  };
  const plot = svg("svg", {role: "img", "aria-label": "Local plan, north up"});
  scene.append(plot);
  const w = plot.clientWidth, h = plot.clientHeight;
  const pts = things.flatMap(t => t.points);
  let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity;
  for (const [x, y] of pts) {
    west = Math.min(west, x); east = Math.max(east, x);
    north = Math.max(north, y); south = Math.min(south, y);
  }
  const scale = Math.min(Math.max(10, w - 112) / Math.max(east - west, 1), (h - 70) / Math.max(north - south, 1));
  const point = ([x, y]) => [w / 2 + (x - (east + west) / 2) * scale, h / 2 - (y - (north + south) / 2) * scale];
  // Only a point search with a recorded centre has a circular footprint.
  if (event?.center && event.radius > 0) {
    const [cx, cy] = point(event.center);
    const r = event.radius * 1000 * scale;
    if (r > 1 && r < Math.hypot(w, h)) {
      plot.append(svg("circle", {cx, cy, r, fill: "var(--selected)", stroke: "var(--accent)", "stroke-dasharray": "3 3"}));
      const note = svg("text", {class: "scale", "text-anchor": "end", x: w - 12, y: h - 12});
      note.textContent = "After · " + event.radius + " mm radius";
      plot.append(note);
    }
  }
  const spots = [];
  for (const [i, thing] of things.entries()) {
    const points = thing.points.map(point);
    const ink = i === 0 ? "var(--accent)" : "var(--ink)";
    const area = thing.shape === "area";
    if (points.length > 1) plot.append(svg(area ? "polygon" : "polyline", {
      points: points.join(" "), stroke: ink, "stroke-width": 3, fill: area ? "var(--selected)" : "none"
    }));
    const [x, y] = points[0];
    plot.append(svg("circle", {cx: x, cy: y, r: i === 0 ? 6 : 4, fill: ink, stroke: "var(--paper)", "stroke-width": 1.5}));
    const left = x < w / 2;
    const label = svg("text", {"text-anchor": left ? "end" : "start", y: y + 4, x: x + (left ? -11 : 11)});
    label.textContent = thing.id.length > 22 ? thing.id.slice(0, 19) + "…" : thing.id;
    plot.append(label);
    const width = label.getComputedTextLength();
    const start = Math.max(6, Math.min(w - width - 6, left ? x - 11 - width : x + 11));
    let top = y + 4;
    for (let j = 0; j < 5 && spots.some(s => Math.abs(top - s.y) < 17 && s.end > start && s.x < start + width); j++)
      top += y > h / 2 ? -18 : 18;
    label.setAttribute("x", left ? start + width : start);
    label.setAttribute("y", top);
    spots.push({x: start, end: start + width, y: top});
  }
  if (east > west || north > south) {
    const mm = 10 ** Math.floor(Math.log10(56 / scale / 1000));
    const length = mm * 1000 * scale < 15 ? 5 * mm : mm;
    const x = 14 + length * 1000 * scale;
    plot.append(svg("path", {d: "M14 " + (h - 17) + "v4H" + x + "v-4", stroke: "var(--muted)", fill: "none"}));
    const scaleText = svg("text", {class: "scale", x: 14, y: h - 22});
    scaleText.textContent = length < 1000 ? length + " mm" : (length / 1000) + " m";
    plot.append(scaleText);
  }
  if (event?.distance) scene.append(create("p", event.distance, "event"));
  scene.append(create("p", things.map(t => t.id + " · " + t.kind).join("     /     "), "legend"));
}

window.addEventListener("resize", () => { if (evidence) step(position); });
window.addEventListener("keydown", e => {
  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || !snapshot) return;
  if (e.key === "ArrowUp" || e.key === "ArrowDown") {
    if (document.body.dataset.state === "ready") choose(selected + (e.key === "ArrowUp" ? -1 : 1), e.repeat);
  } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    step(position + (e.key === "ArrowLeft" ? -1 : 1));
  } else return;
  e.preventDefault();
});
