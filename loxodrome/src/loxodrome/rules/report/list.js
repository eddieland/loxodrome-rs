// Shared filters and selection. Keep the engine occurrence, even when two
// records have the same key. Sorting never changes a finding's sheet number.
let section = "Findings", shown = [], selected;
const narrow = matchMedia("(max-width:780px)");
const dark = matchMedia("(prefers-color-scheme:dark)");
const folded = new Set();
function mount(content) {
  const nav = Object.keys(sets).map(name=>html`<button data-set="${name}">${name} <code>${sizes[name]}</code></button>`);
  if (fatal) {
    put(document.body,html`${heading()}<main class="refusal"><h2>Map refused</h2><p>${fatal.text}</p><code>${fatal.key}</code><p>No verdicts.</p></main>`);
    return;
  }
  put(document.body,html`${heading()}${omissions()}
    <nav aria-label="Results">${nav}<span class="note">A gap means no verdict.</span>
      <div class="options"><button id="run">Run details</button>${units}<button id="theme"></button></div></nav>
    <main>${content}</main>
    <dialog aria-label="Run details"></dialog>`);
  $("h1").prepend(mark.cloneNode(true));
  $("#run").onclick = ()=>{
    const panel = $("dialog");
    put(panel,html`<button id="close">Close</button>${details()}`);
    panel.showModal();
    $("#close").onclick=()=>panel.close();
  };

  function theme(on) {
    document.documentElement.dataset.theme = on?"dark":"light";
    $("#theme").textContent = on ? "Light" : "Dark";
    $("#theme").setAttribute("aria-label",`Switch to ${on?"light":"dark"} mode`);
  }
  theme(dark.matches);
  dark.onchange = e => theme(e.matches);
  $("#theme").onclick = () => theme(document.documentElement.dataset.theme !== "dark");
  if ($("#units")) $("#units").onclick = e => {
    exact = !exact;
    e.currentTarget.setAttribute("aria-pressed",exact);
    refresh(false);
  };
  for (const b of document.querySelectorAll("[data-set]")) b.onclick = () => openSet(b.dataset.set);
  for (const el of document.querySelectorAll(".tools input,.tools select")) el.oninput = () => {
    folded.clear();
    refresh();
  };
  $("#list").onclick = event => {
    const button = event.target.closest("[data-group]");
    if (button) {
      const rule = button.dataset.group;
      if (folded.has(rule)) folded.delete(rule);
      else folded.add(rule);
      refresh(false);
      document.querySelectorAll("[data-group]")[Number(button.dataset.index)]?.focus({preventScroll:true});
    }
    const row = event.target.closest("[data-pos]");
    if (row) choose(shown[row.dataset.pos],true,true);
  };
  $("#query").onkeydown = e => {
    if (shown.length && ["ArrowDown","Enter"].includes(e.key)) {
      e.preventDefault();
      choose(shown[0],true,e.key==="Enter");
    }
  };
  document.addEventListener("keydown",e=>{
    if ($("dialog[open]") || e.altKey || e.ctrlKey || e.metaKey || e.target.closest("input,select,#drawing,dialog")) return;
    if (e.key === "/" && !e.shiftKey && !$("#query").closest("[inert]")) {
      e.preventDefault();
      $("#query").focus();
    }
    if (!shown.length) return;
    const i = shown.indexOf(selected);
    const to = {ArrowDown:i+1, ArrowUp:i-1, Home:0, End:shown.length-1}[e.key];
    if (typeof to !== "number") return;
    e.preventDefault();
    choose(shown[Math.max(0,Math.min(shown.length-1,to))],true);
  });
  openSet(section);
}
const filters = html`<div class="tools">
  <input type="search" id="query" placeholder="Find ID, rule or kind" aria-label="Find ID, rule or kind" aria-keyshortcuts="/">
  <select id="rule" aria-label="Rule"></select>
  <select id="severity" aria-label="Severity">

  </select>
  <output id="total"></output></div>`;
function openSet(name, target) {
  section = name;
  folded.clear();
  for (const b of document.querySelectorAll("[data-set]")) b.setAttribute("aria-pressed",b.dataset.set===section);
  const rules = grouped(sets[section]);
  const part = name==="Trial" ? run.tried : run;
  put($("#severity"),html`<option value="">All levels</option>${levels.map(s=>
    html`<option value="${s}">${cap(s)} (${count(s,part)})</option>`)}`);
  put($("#rule"),html`<option value="">All rules</option>${[...rules].map(([id,rows])=>
    html`<option value="${id}">${id || "Module"} (${included(rows.length,ruleSize(id))})</option>`)}`);
  $("#query").value = $("#severity").value = "";
  $("#severity").hidden = !["Findings","Trial"].includes(name);
  selected = target;
  refresh();
  if (target) choose(target,true);
}
function filtered() {
  const term = $("#query").value.trim().toLowerCase();
  return sets[section].filter(f=>(!$("#rule").value || f.rule === $("#rule").value)
    && (!$("#severity").value || f.severity === $("#severity").value)
    && [f.key,f.rule,ids(f),f.kind,title(f),f.detail,cause(f)].join(" ").toLowerCase().includes(term));
}
function refresh(reset=true) {
  const rows = filtered();
  shown = rows.filter(f=>!folded.has(f.rule));
  if (!shown.includes(selected)) selected = shown[0];
  renderList(rows,reset);
  if (!sets[section].length) put($("#list"),html`<p class="empty">No ${section.toLowerCase()} results.</p>`);
  else if (!rows.length) put($("#list"),html`<p class="empty">No matches. <button id="clear">Clear filters</button></p>`);
  if ($("#clear")) $("#clear").onclick = () => openSet(section);
  if (reset) $("#list").scrollTop = 0;
  choose(selected);
}
function choose(f,focus=false,open=false) {
  selected = f;
  const prev = $("#list [aria-current]");
  if (prev) {
    prev.removeAttribute("aria-current");
    prev.tabIndex = -1;
  }
  const row = $(`[data-pos="${shown.indexOf(f)}"]`);
  if (row) {
    row.setAttribute("aria-current","true");
    row.tabIndex = 0;
    if (focus && !$("#drawing:focus")) row.focus({preventScroll:true});
    if (focus || !prev) row.scrollIntoView({block:"nearest"});
  }
  detail(f,focus,open);
}
function step(direction) {
  const f = shown[shown.indexOf(selected)+direction];
  if (f) choose(f,true);
}
function controls(f) {
  const i=shown.indexOf(f);
  return html`<div class="line">
    <b class="${f.severity}">${level(f)} ${f.number}</b>
    <code>${f.rule}${version(f) ? " v"+version(f) : ""}</code>
    <div class="steps">
      <button id="prev" aria-label="Previous result" ${i===0?"disabled":""}>↑</button>
      <button id="next" aria-label="Next result" ${i===shown.length-1?"disabled":""}>↓</button>
    </div></div>`;
}
function bindSteps() {
  for (const [id,d] of [["prev",-1],["next",1]]) {
    $("#"+id).onclick = () => {
      step(d);
      $("#"+id).focus({preventScroll:true});
    };
  }
}

const included = (n,all)=>n===all?n:n+" of "+all;
function ruleSize(rule) {
  if (section==="Trial") return ["findings","gaps","stopped"].reduce((n,k)=>n+byRule(rule,run.tried,k),0);
  return byRule(rule,run,section==="Passes"?"passed":section.toLowerCase());
}
function notice() {
  const coverage = missing.length + Object.keys(run.not_in_data).length + Object.keys(run.tried.not_in_data).length;
  const note = coverage ? html`<button class="jump" id="missing">Missing tables or columns (${coverage})</button>` : "";
  switch(section) {
    case "Findings": return html`<span>${levels.filter(s=>count(s)).map(s=>plural(count(s),s)).join(" · ")}</span>
      ${schemaRows.length ? html`<button class="jump" id="bad">${schemaRows.length} schema · ${plural(rejected.length,"rejected row")}</button>`:""}${note}`;
    case "Gaps": return html`No verdict.${note}`;
    case "Stopped": return "No results kept for a stopped rule.";
    case "Trial": return html`Excluded · ${size(run.tried.counts.findings)} findings · ${size(run.tried.counts.gaps)} gaps · ${run.tried.stopped.length} stopped
      ${run.tried.passed?html`<button class="jump" id="trialPass">${size(run.tried.counts.passed)} trial passes</button>`:""}${note}`;
    case "Passes": return "Only comparison keys were recorded.";
  }
}
function bindNotice() {
  if ($("#bad")) $("#bad").onclick = () => openSet("Findings",sets.Findings.find(f=>f.rejected)||sets.Findings.find(f=>f.row));
  if ($("#missing")) $("#missing").onclick = () => $("#run").click();
  if ($("#trialPass")) $("#trialPass").onclick = () => {
    const panel = $("dialog");
    put(panel,html`<button id="close">Close</button><h2>Trial passes · ${included(trialPasses.length,size(run.tried.counts.passed))}</h2>
      ${trialPasses.map(f=>html`<div><code>${f.key}</code></div>`)}`);
    panel.showModal();
    $("#close").onclick=()=>panel.close();
  };
}
