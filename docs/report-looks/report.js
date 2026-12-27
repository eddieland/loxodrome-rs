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
const {run, map, judgedAt} = JSON.parse($("#snapshot").textContent);
const park = map.corner[0].id.replaceAll("_"," ");
const date = new Date(judgedAt).toLocaleString("en-GB", {
  day:"numeric", month:"short", year:"numeric", hour:"2-digit", minute:"2-digit", timeZone:"UTC"
}) + " UTC";

// Guidance for these park rules only. All limits, including exceptions, come
// from the judgement. Keep the signed difference for “short” vs “over”.
const checks = new Map(Object.entries({
  "post.clear": ["Post clearance", "Check clearance to the nearest frame this post does not carry."],
  "post.near": ["Support offset", "Check the support link. Measure from the post to the nearest point on its frame."],
  "post.pair": ["Post spacing", "Check both post positions and widen the passage if needed."],
  "net.tested": ["Net test load", "Verify the load in the test log. Arrange a new test if the load was too low."],
  "chute.ends": ["Drop into sand", "Check exit height minus sand depth. Double the height first on a wet chute."],
  "chute.grade": ["Average slope", "Check the height at each end against the full length in plan."],
  "chute.steep": ["Steepest section", "Check both heights on the marked stretch. Measure the rise or fall per metre in plan."],
  "pit.sides": ["Longest pit edge", "Check the longest edge. An adult at its side must be able to reach a child."],
  "pit.size": ["Landing area", "Check the outline and allow space for a second child to land."],
  "slide.gap": ["Slide separation", "Check the marked slide vertex against the other slide on the same post."],
  "post.passage": ["Shared support", "Check the narrowest passage between the two frames on this post."],
  "post.stops": ["Empty frame list", "Handle posts without frames, then rerun the rule."]
}));
const order = [...checks.keys()];
const rejected = run.findings.filter(f => f.row);
const byId = new Map();
for (const kind of ["pit", "chute", "net", "slide", "post"]) {
  for (const row of map[kind]) {
    if (!rejected.some(f => f.subjects.includes(row.id))) byId.set(row.id, {...row,kind});
  }
}
const frames = [...map.slide, ...map.net];
const supports = id => frames.filter(f => f.posts.includes(id));
const linked = id => supports(id).find(f => f.corner)?.corner || map.chute.find(c => c.into===id)?.corner;
const pass = key => ({key, rule:key.split("/")[0], subjects:key.split("/").slice(1).flatMap(s=>s.split("@").map(decodeURIComponent))});
function records(source, type) {
  return source.map(f => {
    const [a,b] = f.subjects || [];
    const area = (byId.get(a)?.corner || byId.get(b)?.corner || linked(a))?.replaceAll("_"," ");
    const [label,action] = checks.get(f.rule) || ["Rejected row", "Survey two distinct positions for the chute and submit the row again."];
    if (f.row) f = {...f,limit:null}; // Schema diagnostics have a placeholder comparison.
    const diff = f.limit ? f.measured - f.limit.value : null;
    return {...f, type, area, label, action, diff, off:Math.abs(diff), subjects:f.subjects || []};
  }).sort((a,b) => (a.row ? 99 : order.indexOf(a.rule)) - (b.row ? 99 : order.indexOf(b.rule)))
    .map((f,i) => ({...f, number:i+1}));
}
const sets = {
  Findings:records(run.findings, "Finding"),
  Gaps:records(run.gaps, "Gap"),
  Stopped:records(run.stopped, "Stopped"),
  Trial:records(run.tried.findings, "Trial"),
  Passes:records(run.passed.map(pass), "Pass")
};
const trialPasses = records(run.tried.passed.map(pass), "Trial pass");
const count = level => run.findings.filter(f => f.severity === level).length;
const cap = text => text[0].toUpperCase() + text.slice(1);
const level = f => f.type === "Finding" ? cap(f.severity) : f.type==="Trial" ? "Trial "+f.severity : f.type;
const ids = f => f.subjects.join(" · ");
const full = f => f.subjects.map(id => (byId.get(id)?.kind || f.kind || "") + " " + id).join(" and ");
const version = f => f.version ?? run.builds[f.rule]?.version;
const title = f => f.row ? "Rejected row" : f.label;
const cause = f => f.reason === "schema" ? "Row rejected" : f.reason === "missing_value" ? "Missing test load" :
  f.reason === "missing_height" ? "Height missing" : f.reason === "cannot_measure" ? "Wet chute" : f.reason;
function next(f) {
  if (f.type === "Gap") {
    return {schema:"Correct the rejected row and rerun the check.", missing_value:"Enter the test weight from the net’s load log.",
      missing_height:"Survey the missing height on this chute.", cannot_measure:"Arrange a separate slope survey for this wet chute."}[f.reason];
  }
  return f.type==="Pass" || f.type==="Trial pass" ? "The check passed. Only the comparison key was recorded." : f.action;
}
let exact = false;
function amount(f, n = f.measured) {
  if (f.rule === "pit.size") return (n/100).toFixed(2) + " m²";
  if (f.limit.name.endsWith("_for_each_m")) return n + " mm/m";
  if (f.unit === "mm" && !exact && f.off >= 10) {
    // Don't let rounding hide a breach or make unequal readings look equal.
    const rounded = v => Math.round(v/10);
    const cm = n===f.off ? Math.abs(rounded(f.measured)-rounded(f.limit.value)) : rounded(n);
    return (cm/100).toFixed(2) + " m";
  }
  return n + " " + f.unit;
}
const limit = f => (f.limit.name.startsWith("min_") ? "≥ " : "≤ ") + amount(f, f.limit.value);
const delta = f => amount(f, f.off) + (f.diff < 0 ? " short" : " over");
function summary(f) {
  if (f.limit) return `${amount(f)} · ${limit(f)} · ${delta(f)}`;
  if (f.row) return `${cap(f.kind)} row ${f.row} repeats the same position. The row was left out.`;
  if (f.why) return "The example has a post with no frames. The rule tried to read the first frame.";
  return cause(f) || f.type;
}
function heading() {
  return html`<header><h1>${park}</h1><span><code>tests/park</code> · ${Object.keys(run.builds).length} rules</span>
    <time>${date}</time><strong>${run.stopped.length ? "Incomplete" : "Checked"} · ${run.findings.length} findings</strong></header>`;
}
const units = html`<button id="units" aria-pressed="false" title="Toggle exact millimetres">Exact mm</button>`;
