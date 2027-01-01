// Size against the narrower page (A4) and the shorter page (Letter).
// Measure the actual names, sentences and wrapping in the reader's fonts.
const paper = document.createElement("div");
paper.id="sheets";
document.body.append(paper);
const folio = n=>String(n).padStart(2,"0");
const box = html`<span class="box"></span>`;
const guide = html`<div class="guide">${all.some(f=>f.plan) ?
  "North up · each plan fitted separately · "+(local?"metres east and north of "+degrees(origin):"longitude, latitude") : "No map pins"}</div>
  <div class="fault labels"><b>No.</b><b>Subjects and pin</b><b>Plan</b><b>Measured</b><b>Limit</b><b>Difference</b><b>Check</b></div>`;
function fault(f,mixed) {
  const position = f.no_place ? "No map pin" : !f.plan ? "Unplaced" : local ? offsets(f.plan.pin) : degrees(f.plan.places[0][1]);
  return html`<div class="fault" data-fault="${f.number}">
    <b class="num">${f.number}</b>
    <div class="place"><strong>${ids(f)}</strong> ${f.kind}
      ${mixed?level(f):""}${several.has(f.rule)?html`<code>${f.limit.name}</code>`:""}<code>${position}</code>
      ${shownWithoutPin(f)}</div>
    ${plan(f,true)}
    <span>${reading(f)}</span><span>${limit(f)}</span><strong>${delta(f)}</strong>${box}</div>`;
}
function blocks() {
  const result = [];
  function add(title,rows) {
    if (rows.length) result.push(html`<div class="grouping"><div class="rule">${title}</div>${rows}</div>`);
  }
  for (const [part,items] of [[run,sets.Findings],[run.tried,sets.Trial]]) {
    const trial = part===run.tried;
    const prefix = trial?"Trial · ":"";
    const faults = items.filter(f=>f.limit);
    for (const [id,group] of grouped(faults.slice(0,bound))) {
      const f=group[0], n=byRule(id,part,"findings");
      const severity = new Set(group.map(g=>g.severity));
      add(html`<h3>${prefix}${title(f)}</h3> <code>${id} v${version(f)}</code>
        <b>${included(group.length,n)} · ${severity.size===1?level(f):"Mixed"}</b>
        <p>${limitNames(group)}${next(f)?" · "+next(f):""}</p>`,
        group.map(g=>fault(g,severity.size>1)));
    }
    const decisions = items.filter(f=>f.severity && f.reason);
    for (const [id,group] of grouped(decisions.slice(0,bound))) {
      add(html`<h3>${prefix}${title(group[0])}</h3> <code>${id} v${version(group[0])}</code>`,
        group.map(f=>html`<div class="issue">${box}<strong>${level(f)} ${f.number} · ${ids(f)}</strong>
          <p>${f.reason}</p>${plan(f,true)}${shownWithoutPin(f)}</div>`));
    }
    const skips = trial ? items.filter(f=>f.type==="Trial skip") : sets.Skips||[];
    add(prefix+"Skipped",skips.map(f=>html`<div class="gap"><code>${f.key}</code> <b>${f.reason}</b></div>`));
    const issues = items.filter(f=>f.row);
    add(prefix+"Schema findings",issues.slice(0,bound).map(f=>html`<div class="issue">
      ${box}<strong>${level(f)} ${f.number} · ${f.rejected?"Rejected row":"Schema"}</strong>
      <code>${f.key}</code><p>${f.detail || f.kind+" row "+f.row}</p></div>`));
    const gaps = trial ? items.filter(f=>f.type==="Trial gap") : sets.Gaps;
    add(prefix+"Gaps · no verdict",gaps.map(f=>html`<div class="gap"><code>${f.key}</code>
      <b>${cause(f)}</b><span>${f.cause||next(f)}</span></div>`));
    const stops = trial ? items.filter(f=>f.why) : sets.Stopped;
    add(prefix+"Stopped · no results kept",stops.map(f=>html`<div class="issue"><code>${f.rule || f.file || "Module"}</code> ${f.why}</div>`));
  }
  if (leftOut || missing.length || total(run.not_in_data) || total(run.tried.not_in_data) || run.notes.length)
    add("Coverage and notes",[html`<div class="issue">${coverage()}</div>`]);
  for (const [part,items] of [[run,sets.Passes],[run.tried,trialPasses]]) {
    if (!items?.length) continue;
    const rows=[];
    for (let i=0;i<items.length;i+=3) rows.push(html`<div class="keys">${items.slice(i,i+3).map(f=>html`<code>${f.key}${f.readings?" · "+passText(f):""}</code>`)}</div>`);
    add((part===run?"Passes":"Trial passes")+" · "+included(items.length,size(part.counts.passed)),rows);
  }
  if (omitted || printOmissions()) {
    for (const part of [run,run.tried]) {
      const counts = Object.entries(part.counts).flatMap(([type,rules])=>Object.entries(rules).map(([rule,kinds])=>
        html`<div class="build"><code>${rule || "Module"}</code> · ${type} · ${Object.entries(kinds).map(([k,n])=>
          type==="findings"?plural(n,k):n).join(" · ")}</div>`));
      add(part===run?"Full counts":"Full trial counts",counts);
    }
  }
  add("Builds · "+(run.passed?"comparison keys recorded":"passes not recorded"),[
    html`<div class="build">Map <code>${run.map_digest}</code> · Schema ${schema.name} v${schema.version} <code>${schema.digest}</code></div>`,
    ...Object.entries(run.builds).map(([id,b])=>html`<div class="build"><code>${id} v${b.version}</code> · module ${b.module}${b.source?" · source "+b.source:""}</div>`)
  ]);
  return result;
}
function printOmissions() {
  return [sets.Findings,sets.Trial].reduce((n,items)=>n+
    Math.max(0,items.filter(f=>f.limit).length-bound)+Math.max(0,items.filter(f=>f.severity && f.reason).length-bound)+Math.max(0,items.filter(f=>f.row).length-bound),0);
}
function paginate() {
  $("dialog[open]")?.close();
  const extra = printOmissions();
  const top = html`${heading()}<div class="block"><b class="num folio">00 / 00</b><h2>Inspection sheet</h2>
    <p>${[breakdown(),rejected.length?plural(rejected.length,"rejected row"):"",run.passed?plural(size(run.counts.passed),"pass"):""].filter(Boolean).join(" · ")}</p>
    <p>${plural(sizes.Gaps,"gap")} (no verdict) · ${sizes.Stopped} stopped · ${plural(sizes.Trial+size(run.tried.counts.passed),"trial result")} excluded</p>
    ${omissions()}${extra?html`<p><b>${extra} further results omitted in print.</b></p>`:""}
    </div>`;
  const foot = html`<footer><span>Checked by</span><span>Date</span><code>${name}</code></footer>`;
  put(paper,html`<article><div id="top">${top}</div><div id="guide">${guide}</div>
    ${blocks()}${foot}<div id="height"></div></article>`);
  const source = $("article");
  source.querySelector("h1").prepend(mark.cloneNode(true));
  const height = el=>el.getBoundingClientRect().height;
  const room = height($("#height"))-height($("#top"))-height($("#sheets footer"));
  const guideHeight = height($("#guide"));
  const groups = [...source.querySelectorAll(".grouping")].map(g=>({
    head:g.firstElementChild, rows:[...g.children].slice(1)
  }));
  const pages=[];
  let left=0;
  for (const {head,rows} of groups) {
    const faults = rows[0].classList.contains("fault");
    const titleHeight = height(head);
    let newGroup=true;
    for (const row of rows) {
      const h = height(row);
      if (!pages.length || (faults && !pages.at(-1).faults) || left<h+(newGroup?titleHeight:0)) {
        pages.push({faults,rows:[]});
        left=room-(faults?guideHeight:0);
        newGroup=true;
      }
      const page=pages.at(-1);
      if (newGroup) {
        page.rows.push(head.cloneNode(true));
        left-=titleHeight;
        newGroup=false;
      }
      page.rows.push(row);
      left-=h;
    }
  }
  const sheets = pages.map(({faults,rows},i)=>{
    const a=document.createElement("article");
    put(a,html`${top}${faults?guide:""}${foot}`);
    a.querySelector("h1").prepend(mark.cloneNode(true));
    a.querySelector(".folio").textContent=folio(i+1)+" / "+folio(pages.length);
    a.querySelector("footer").before(...rows);
    return a;
  });
  paper.replaceChildren(...sheets);
}
window.addEventListener("beforeprint",paginate);
window.addEventListener("afterprint",()=>paper.replaceChildren());
$("#print").onclick=()=>window.print();
