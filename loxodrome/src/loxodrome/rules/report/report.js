// Markup can come only from these templates. Treat every substitution as text,
// including quoted attributes, SVG labels and the host's own diagnostics.
class Markup {
  constructor(value) { this.value = value; }
}
function escape(value) {
  if (value instanceof Markup) return value.value;
  if (Array.isArray(value)) return value.map(escape).join("");
  return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}
const html = (strings, ...args) => new Markup(strings.reduce((s, part, i) => s + escape(args[i-1]) + part, ""));
const $ = selector => document.querySelector(selector);
const put = (node, content) => { node.innerHTML = escape(content); };
const embedded = document.body.hasAttribute("data-embedded");
const node = $("#snapshot");
let payload = node.content.textContent;
if (node.dataset.packed==="1") {
  const bytes = Uint8Array.from(atob(payload), c=>c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate"));
  payload = await new Response(stream).text();
}
const {run, schema, name, profile, time, things, context, rules, about, fields, bound, omittedDrawings} = JSON.parse(payload);
payload = null;
const mark = $("#mark").content;
const byId = new Map(Object.entries(things));
for (const [id,t] of byId) t.id = id;
const get = (obj,k) => Object.prototype.hasOwnProperty.call(obj,k) ? obj[k] : undefined;
const declared = f => get(rules,f.rule);
const cap = s => s ? s[0].toUpperCase()+s.slice(1) : "";
const words = s => cap(s?.replaceAll("_"," "));
const ids = f => f.subjects.join(" · ");
const full = f => f.subjects.map(id=>[byId.get(id)?.kind || f.kind,id].filter(Boolean).join(" ")).join(" and ");
const version = f => f.version ?? get(run.builds,f.rule)?.version;
const total = group => Object.values(group||{}).reduce((a,b)=>a+b,0);
const size = counts => Object.values(counts||{}).reduce((a,g)=>a+total(g),0);
const count = (level, part=run) => Object.values(part.counts.findings).reduce((n,g)=>n+(g[level]||0),0);
const levels = ["error","warning","info"];
const plural = (n,s) => n+" "+s+(n===1 || s==="info" ? "" : s.endsWith("pass")?"es":"s");
const breakdown = ()=>levels.filter(s=>count(s)).map(s=>plural(count(s),s)).join(" · ");
const grouped = rows=>{
  const groups = new Map();
  for (const f of rows) {
    if (!groups.has(f.rule)) groups.set(f.rule,[]);
    groups.get(f.rule).push(f);
  }
  return groups;
};
const schemaRows = run.findings.filter(f=>f.row);
const rejected = schemaRows.filter(f=>f.rejected);
const missing = Object.entries(run.missing_tables || {});
const omitted = run.omitted+run.tried.omitted;
const fatal = run.problems[0];
const incomplete = size(run.counts.stopped) || missing.length || size(run.counts.gaps) || total(run.not_in_data);
const findings = size(run.counts.findings);
const byRule = (rule,part,kind) => total(get(part.counts[kind],rule));
function passes(part) {
  // Both lists are sorted by key. Repeated links have repeated readings.
  let at = 0;
  return (part.passed || []).map(key=>{
    const [rule,...subjects] = key.split("#",1)[0].split(/[@/]/).map(decodeURIComponent);
    const row = part.pass_readings?.[at];
    const readings = row?.key===key ? part.pass_readings[at++].readings : null;
    return {key,rule,subjects,readings};
  });
}
function passText(f) {
  return (f.readings || []).map(r=>{
    const value = n=>[n,r.unit].filter(x=>x!=="").join(" ");
    const limits = r.limits.map(l=>l.upper!=null
      ? "at most "+value(l.value)+" or at least "+value(l.upper)
      : r.sense.replaceAll("_"," ")+" "+value(l.value));
    return r.name+" · "+boundText(r)+value(r.measured)+" · "+limits.join(", ")+" ("+r.comparison+")";
  }).join(" / ");
}
function records(source,type) {
  return source.map(f=>{
    const [first] = f.subjects || [];
    const kind = f.kind || byId.get(first)?.kind;
    const text = declared(f)?.text.trim() || "";
    const [label,...more] = text.split("\n");
    const diff = f.limit && !f.limit.upper ? f.measured - f.limit.value : null;
    return {...f, type, kind, label:label || (f.row ? words(f.rule.slice(7)) : f.rule || f.file || "Module"),
      action:more.join(" ").trim(), rule:f.rule||"", diff, off:diff==null?null:Math.abs(diff), subjects:f.subjects||[]};
  });
}
function order(rows) {
  const rank = f=>f.row ? 3 : f.severity ? levels.indexOf(f.severity) : 4;
  // Keep a rule together even when exceptions change its severity.
  const groups = [...grouped(rows).values()];
  const worst = group=>group.reduce((n,f)=>Math.min(n,rank(f)),5);
  return groups.sort((a,b)=>worst(a)-worst(b)).flat().map((f,i)=>{f.number=i+1;return f;});
}
const sets = {
  Findings:order(records(run.findings,"Finding")),
  Gaps:order(records(run.gaps,"Gap")),
  Stopped:order(records(run.stopped,"Stopped")),
  Trial:order([...records(run.tried.findings,"Trial"), ...records(run.tried.gaps,"Trial gap"),
    ...records(run.tried.skipped||[],"Trial skip"), ...records(run.tried.stopped,"Trial stop")])
};
const sizes = {Findings:findings,Gaps:size(run.counts.gaps),Stopped:size(run.counts.stopped),
  Trial:size(run.tried.counts.findings)+size(run.tried.counts.gaps)+size(run.tried.counts.skipped)+size(run.tried.counts.stopped)};
if (run.skipped) {
  sets.Skips = order(records(run.skipped,"Skip"));
  sizes.Skips = size(run.counts.skipped);
}
if (run.passed) {
  sets.Passes = order(records(passes(run),"Pass"));
  sizes.Passes = size(run.counts.passed);
}
const trialPasses = passes(run.tried);
const level = f => f.type==="Finding" ? cap(f.severity) : f.type==="Trial" ? "Trial "+f.severity : f.type;
// Sheet numbers change when another finding appears. Keep them out of passages
// that readers can annotate across editions.
const resultLabel = f => embedded ? level(f) : level(f)+" "+f.number;
const title = f => f.label;
// A rule may check several readings with the same unit and report only one.
const several = new Set(Object.keys(rules).filter(id=>Object.values(rules[id].sense).filter(Boolean).length>1));
const showName = f=>several.has(f.rule) || !f.unit;
const limitNames = group => [...new Set(group.flatMap(f=>[f.limit?.name,f.limit?.upper?.name].filter(Boolean)))].join(", ");
const suffix = code => code ? ` [${code}]` : "";
const cause = f => f.reason && (f.severity || f.type==="Skip" || f.type==="Trial skip") ? f.reason : [words(f.reason),f.about].filter(Boolean).join(" · ") + (f.reason ? suffix(f.code) : "");
const field = f=>(f.property || f.reason==="missing_value" || f.reason==="missing_link")
  ? get(get(fields,f.kind)||{},f.property||f.about) : "";
const next = f=> f.reason || f.row ? field(f) : f.type==="Pass" ? "" : f.action;

let exact = false;
function amount(f,n=f.measured,difference=false) {
  if (!exact && f.limit?.comparison!=="exact" && f.unit==="mm" && f.off>=10 && [f.measured,f.limit.value].every(x=>Math.abs(x)<1e12)) {
    const rounded = v=>Math.round(v/10);
    // A reading can equal its own shortfall. Only round a difference by subtraction.
    const cm = difference ? Math.abs(rounded(f.measured)-rounded(f.limit.value)) : rounded(n);
    return (cm/100).toFixed(2)+" m";
  }
  return [n,f.unit].filter(x=>x!=="" && x!=null).join(" ");
}
const boundText = f=>f.bound==="lower"?"≥ ":f.bound==="upper"?"≤ ":"";
const reading = f=>boundText(f)+amount(f)+(f.limit?.comparison ? " ("+f.limit.comparison+")" : "");
function limit(f) {
  const {name,value,upper,certain,break_at} = f.limit;
  const sense = get(declared(f)?.sense||{}, name);
  const sign = sense===1 ? (break_at?"< ":"≤ ") : sense===-1 ? (break_at?"> ":"≥ ") : "";
  const edge = amount(f,value);
  const allowed = upper ? "≤ "+edge+" or ≥ "+amount(f,upper.value) : sign+edge;
  return (certain===false ? "Possible · ":"")+allowed;
}
function delta(f) {
  if (f.limit.certain===false) return "Possible breach";
  if (f.limit.upper) return "Inside band";
  if (f.diff===0) return f.bound?"At or beyond limit":"Equality fails";
  return (f.bound?"≥ ":"")+amount(f,f.limit.comparison==="exact" ? Number(f.off.toPrecision(12)) : f.off,true)+(f.diff<0?" short":" over");
}
function summary(f) {
  if (f.limit) return `${reading(f)} · ${limit(f)} · ${delta(f)}`;
  if (f.why) return f.why + suffix(f.code);
  return f.detail || cause(f) || passText(f) || f.type;
}
function heading() {
  return html`<header><h1>${name}</h1><span><code>${schema.name}</code>${fatal?"":" · "+plural(Object.keys(run.builds).length,"rule")}${profile?" · "+profile:""}</span>
    ${time?html`<time>${time}</time>`:""}<strong>${fatal?"Map refused":(incomplete?"Incomplete":"Checked")+" · "+plural(findings,"finding")}</strong></header>`;
}
function omissions() {
  if (!omitted && !omittedDrawings) return "";
  const missing = [];
  if (embedded) {
    for (const [key,label] of [["findings","finding"],["gaps","gap"],["stopped","stop"],["passed","pass"],["skipped","skip"]]) {
      const n = [run,run.tried].reduce((sum,p)=>sum+size(p.counts[key])-(p[key]?.length||0),0);
      if (n) missing.push(plural(n,label));
    }
  } else if (omitted) missing.push(omitted.toLocaleString("en-US")+" results");
  if (omittedDrawings) missing.push(plural(omittedDrawings,"drawing"));
  return html`<p class="sample">Sample · ${missing.join(", ")} omitted · Totals cover the full run.</p>`;
}
function coverage() {
  return html`${missing.map(([table,list])=>html`<p>Missing table <code>${table}</code> · ${list.join(", ")}</p>`)}
    ${[run,run.tried].map(part=>Object.entries(part.not_in_data).map(([field,n])=>
      html`<p>${part===run?"":"Trial · "}No verdict for ${n} · <code>${field}</code> absent${suffix(part.not_in_data_code)}</p>`))}
    ${run.notes.map(n=>html`<p><code>${n.rule}</code> · ${n.text}</p>`)}`;
}
function details() {
  return html`<h2>Run details</h2><p>${name} · ${run.map_digest}</p>
    <p>Schema ${schema.name} v${schema.version} · ${schema.digest}</p>
    ${profile?html`<p>Profile · ${profile}</p>`:""}
    ${embedded?html`<p>For a printed sheet, open the original inspection file.</p>`:""}
    ${coverage()}
    ${run.passed?"":html`<p>Passes were not recorded.</p>`}
    ${embedded && omitted?html`<p>The shared page can omit errors, schema findings and stops. Search covers included rows. Check the original inspection file for more.</p>`:
      omitted?html`<p>All errors, schema findings and stops are included. Other results share ${bound} places per list across rules, with at least one per rule. Search covers included rows.</p>`:""}
    ${[run,run.tried].map(part=>html`<h3>${part===run?"Active":"On trial"} · full counts</h3>
      ${Object.entries(part.counts).map(([kind,groups])=>html`<p>${cap(kind)} · ${size(groups)}</p>
        ${Object.entries(groups).map(([id,counts])=>html`<div><code>${id||"Module"}</code> · ${Object.entries(counts).map(([k,n])=>kind==="findings"?plural(n,k):n).join(" · ")}</div>`)}`)}`)}
    <h3>Builds</h3>
    ${Object.entries(run.builds).map(([id,b])=>html`<p><code>${id} v${b.version}</code> · module ${b.module}${b.source?" · source "+b.source:""}</p>`)}`;
}
const units = run.findings.concat(run.tried.findings).some(f=>f.unit==="mm") ?
  html`<button id="units" aria-pressed="false" title="Toggle exact millimetres">Exact mm</button>` : "";
