// Run with Node 22+. An invented snapshot in local millimetres, never a judgement.
import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";

const read = name => readFileSync(new URL(name, import.meta.url), "utf8").replaceAll("\r\n", "\n");
const data = JSON.parse(read("park.json"), (_, v) => {
  if (typeof v === "number" && !Number.isSafeInteger(v)) throw Error("Expected a whole count");
  if (v && typeof v === "object" && !Array.isArray(v)) {
    return Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]]));
  }
  return v;
});
const { run, rules, findings, map, problems, gaps } = data;
const esc = s => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const number = n => esc(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
const name = id => esc(map[id][0] + " " + id);
const list = (items, render) => items.map(render).join("\n");
const active = ['main:not(:has(.finding:target)) a[href="#f1"]',
  ...findings.map((_,i) => `main:has(${link(i+1)}:target) a[href="${link(i+1)}"]`)];
const css = read("report.css") + `
:is(${active.join(",")}) {background:var(--tint); border-color:var(--grid)}
:is(${active.join(",")}) .icon:last-child {visibility:visible}
`;
const hash = createHash("sha256").update(css).digest("base64");
// Everything outside the fixed template comes from the fixture as escaped
// text or numbers. Never substitute an id into an attribute name or link.
const errors = findings.filter(f => f.severity === "error").length;
const icon = path => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>`;
const next = icon("M9 6l6 6-6 6"), prev = icon("M15 6l-6 6 6 6");
const info = icon("M12 3a9 9 0 1 0 .01 0M12 11v5m0-9v.5");
const error = icon("M8 2h8l6 6v8l-6 6H8l-6-6V8ZM12 7v6m0 3v.5");
const warning = icon("M10 4q2-3 4 0l9 15q1 2-2 2H3q-3 0-2-2ZM12 9v5m0 3v.5");
const index = icon("M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11");
const severity = f => f.severity === "error" ? "Error" : "Warning";
const mark = f => f.severity === "error" ? error : warning;
function link(n) {
  if (!Number.isInteger(n) || !findings[n-1]) throw Error("Missing finding");
  return "#f" + n;
}

// Draw the stored points in a local plane. For the straight eastbound chutes,
// easting is also distance along the chute. Both axes have the same scale.
function drawing(f, rule) {
  const [a,b] = f.subjects;
  const points = f.inset ? map[a].slice(2,4) : map[a].slice(1);
  const side = !!f.shown?.to, room = f.rule === "post.clear";
  const line = side ? [f.at, f.shown.to] : f.line;
  const all = [...points, ...(b ? map[b].slice(1) : [])];
  const xs = all.map(p => p[0]), ys = all.map(p => side ? p[2] : p[1]);
  const span = vs => Math.max(...vs)-Math.min(...vs);
  const mid = vs => Math.min(...vs)+span(vs)/2;
  const scale = f.detail ? .38 : room ? .092 : Math.min(462/span(xs), 172/span(ys));
  const origin = f.detail ?? (room ? map[a][1] : [mid(xs),mid(ys)]);
  const xy = p => [Math.round((room?322:330)+(p[0]-origin[0])*scale),
                   Math.round((room?176:144)-(p[side?2:1]-origin[1])*scale)];
  const text = (x,y,s,style="") => `<text class="${style}" x="${x}" y="${y}">${esc(s)}</text>`;
  const circle = (p,r,style) => `<circle class="${style}" cx="${p[0]}" cy="${p[1]}" r="${r}"/>`;
  const path = (ps,style,closed=false) => `<path class="${style}" d="M${ps.map(xy).join("L")}${closed?"Z":""}"/>`;
  const pin = side ? [...f.at,points.find(p => p[0]===f.at[0])[2]] : f.at;
  const foot = xy(pin);
  let body = "";
  for (const id of [...(f.context || []), ...f.subjects]) {
    const [kind,...ps] = map[id];
    const style = id === a ? "subject" : id === b ? "against" : "nearby";
    if (kind === "Post") body += circle(xy(ps[0]),id===a?11:7,style);
    else if (kind === "Pit") body += path(ps,style+" area",true);
    else {
      const linePoints = id === a ? points : ps;
      body += path(linePoints,style) + list(linePoints,p => circle(xy(p),5,style+" vertex"));
    }
  }
  if (room) {
    body += circle(xy(points[0]),rule.value*scale,"boundary") +
      text(370,216,"Post P","green") + text(199,65,"Net N","blue") +
      text(247,221,"Slide S","muted") + text(568,173,"Pit B","muted") + text(108,116,"Post Q","muted");
  } else if (f.detail) {
    body += text(455,154,"Slide S","green") + text(236,79,"Post P","blue");
  } else if (side) {
    body += text(560,35,"Side view") + list(points,p => text(xy(p)[0]+(p[2]?0:18),xy(p)[1]-18,p[2]/1000+" m"));
  } else {
    body += text(330,33,map[a][0]+" "+a,"green");
    if (b) body += text(xy(map[b][1])[0]-62,xy(map[b][1])[1]+7,map[b][0]+" "+b,"blue");
  }
  if (line) {
    const ends = side ? line.map(p => points.find(q => q[0]===p[0])) : line;
    const [x,y] = xy(ends[0]), [u,v] = xy(ends[1]);
    body += path(ends,side?"slope":"distance") + list(ends,p => circle(xy(p),6,"end"));
    if (!side) {
      const tx = (x+u)/2+(room?-73:f.detail?-95:b?74:0), ty = (y+v)/2+(room?14:f.detail?12:b?0:-26);
      body += `<rect x="${tx-58}" y="${ty-18}" width="116" height="36" rx="8" class="measure"/>` +
        text(tx,ty+7,number(f.measured)+" "+rule.unit,"value");
    }
  }
  const step = f.inset ? 100 : scale > .16 ? 500 : 1000;
  const north = text(624,33,"N")+'<path class="north" d="M624 40l10 27-10-6-10 6Z"/>';
  let overview = "";
  if (f.inset) {
    const start = map[a][1][0], end = map[a].at(-1)[0];
    const x = 70 + 500 * (f.at[0]-start)/(end-start);
    overview = `<svg class="plan overview" viewBox="0 0 660 126" role="img"
      aria-label="Chute H runs 10 km east. The fault begins at 6 km.">
      ${north}${text(99,32,"Plan · 10 km")}${text(x,32,"6 km")}
      <path class="subject" d="M70 61H570"/>${circle([x,61],8,"pin")}
      <path class="bar" d="M70 96v7h100v-7"/>${text(210,106,"2 km")}</svg>`;
  }
  return overview + `<svg class="plan" viewBox="0 0 660 288" role="img" aria-label="${esc(f.alt)}">
    <title>${esc(f.alt)}</title>${body}${circle(foot,8,"pin")}
    ${side?"":north}
    <path class="bar" d="M26 258v7h${Math.round(step*scale)}v-7"/>${text(26+step*scale/2,249,step/1000+" m")}</svg>`;
}

function item(f,i) {
  return `<li><a href="${link(i+1)}" class="${severity(f)}">${mark(f)}
    <span><b>${esc(f.title)}</b><small>${f.subjects.map(name).join(" · ")}</small></span>
    <span class="sr">${severity(f)}</span>${next}</a></li>`;
}

function locations(f) {
  const [a,b] = f.subjects;
  const point = ([x,y]) => `${x/1000} m E, ${y/1000} m N`;
  const row = (label,p) => `<div><dt>${label}</dt><dd>${point(p)}</dd></div>`;
  const [post,frame] = f.rule === "post.clear" ? [a,b] : [b,a];
  if (frame && post) {
    const nearest = f.shown?.near ?? f.at;
    return row(name(post),map[post][1]) + row("Nearest point on "+name(frame),nearest) +
      row(name(frame)+" start",map[frame][1]) + row(name(frame)+" end",map[frame][2]);
  }
  if (f.shown?.to) return row("Stretch starts",f.at) + row("Stretch ends",f.shown.to);
  if (f.line) return row("Edge starts",f.at) + row("Edge ends",f.line[1]);
  return row(name(a)+" first vertex",f.at);
}

function finding(f,i) {
  const rule = rules[f.rule], ex = f.exception;
  const limit = ex?.value ?? rule.value;
  const stat = (label,n) => `<div><dt>${esc(label)}</dt><dd>${number(n)} <span>${esc(rule.unit)}</span></dd></div>`;
  const step = (j,label,arrow) => findings[j] ? `<a href="${link(j+1)}" aria-label="${label} finding">${arrow}</a>` : "";
  return `<article class="card finding ${severity(f)}" id="f${i+1}" tabindex="-1" aria-labelledby="title${i}">
    <div class="tools"><span class="badge">${mark(f)} ${severity(f)}</span>
      <code>${esc(f.rule)} <span>v${esc(rule.version)}</span></code>
      <nav aria-label="Findings"><a class="mobile" href="#list" aria-label="All findings">${index}</a>
        <span>${i+1} of ${findings.length}</span>${step(i-1,"Previous",prev)}${step(i+1,"Next",next)}</nav></div>
    <h2 id="title${i}">${esc(f.heading)}</h2>
    <dl class="stats">${stat("Measured",f.measured)}${stat(rule.sense,limit)}
      ${stat(f.measured>limit?"Over by":"Short by",Math.abs(limit-f.measured))}</dl>
    ${drawing(f,rule)}
    <p>${esc(rule.why)} ${esc(f.action)}</p>
    ${ex?`<p><strong>Exception</strong> · ${esc(ex.where)} reduces the general limit of ${number(rule.value)} mm to ${number(ex.value)} mm.
      ${esc(ex.why)} — ${esc(ex.by)}, <code>${esc(ex.source)}</code></p>`:""}
    <div class="record">
      <h3>From the west gate</h3>
      <dl class="positions">${locations(f)}</dl>
      <code>${esc(f.key)}</code> · <code>${esc(rule.name)}</code>
    </div>
    ${f.related?`<p class="related">Nearby findings ${list(f.related,n=>`<a href="${link(n)}">${esc(findings[n-1].title)}</a>`)}</p>`:""}
    <a class="mobile back" href="#list">All findings</a>
  </article>`;
}

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-${hash}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(run.map)} · Map report ${esc(run.revision)}</title>
<style>${css}</style>
</head>
<body>
<header>
  <div class="mast"><b><svg viewBox="0 0 36 36" aria-hidden="true">
    <path d="M4 12Q10 0 21 4T33 20Q30 33 17 32T4 12Z M9 15Q13 5 21 9T28 21Q24 29 16 27T9 15Z M14 16Q17 10 21 14T22 22Q14 26 14 16Z"/>
  </svg>Loxodrome</b><span>Map report</span><time>${esc(run.date)}</time><span>Run ${esc(run.revision)}</span></div>
  <div class="hero"><div><h1>${esc(run.map)}</h1> <strong>${error}${esc(run.status)}</strong>
    <p>${errors} errors and ${gaps.length} gaps block release. <span class="cause">One gap comes from a rejected row.</span><br>
      <span>${esc(run.profile)} &nbsp;·&nbsp; ${findings.length-errors} warnings &nbsp;·&nbsp; ${run.stopped.length} rules stopped</span></p></div>
    ${read("park.svg")}</div>
</header>
<nav class="tabs" aria-label="Report sections">
  <a href="#f1">Findings <b>${findings.length}</b></a><a href="#gaps">Gaps <b>${gaps.length}</b></a>
  <a href="#rows">Broken row <b>${problems.length}</b></a><a href="#run">${info} <span>Run</span> details</a>
</nav>
<main>
  <nav id="list" aria-label="All findings" tabindex="-1"><h2>All findings</h2><ol>${list(findings,item)}</ol></nav>
  ${list(findings,finding)}
  <section id="gaps" class="card" tabindex="-1"><h2>Gaps · No verdict</h2>
    ${list(gaps,g=>`<h3>${name(g.subjects[0])} · ${g.cause?"Row rejected":esc(g.about)}</h3><p>${esc(g.text)}</p>
    <code>${esc(g.key)} · ${esc(g.reason)}</code>
    ${g.cause?'<p><a href="#rows">See the broken row</a></p>':""}`)}</section>
  <section id="rows" class="card" tabindex="-1"><h2>Broken row · Left out of the map</h2>
    ${list(problems,p=>`<h3>${name(p.id)} · row ${esc(p.row)} of the ${esc(p.kind)} table (one-based)</h3>
    <p>${esc(p.text)}.</p><p>${esc(p.action)}</p>
    <code>${esc(p.key)}</code><p><a href="#gaps">See the affected check</a></p>`)}</section>
  <section id="run" class="card" tabindex="-1"><h2>Run details</h2>
    <h3>${esc(run.profile)} · ${esc(run.status)}</h3><p>${esc(run.policy)}</p>
    <h3>Coverage · ${esc(run.schema)}</h3><p>${esc(run.coverage)}</p>
    <p>All ${findings.length} findings are included. This invented survey uses metres east and north of the west gate.</p>
    <p>${list(Object.entries(rules),([k,r])=>`<code>${esc(k)} v${esc(r.version)}</code>`).replaceAll("\n"," · ")}</p></section>
</main>
<footer>${esc(run.map)} · Invented survey</footer>
<template id="park-data">${esc(JSON.stringify(data))}</template>
</body>
</html>
`;
writeFileSync(new URL("park.html", import.meta.url), html.replace(/^ +$/gm, ""));
