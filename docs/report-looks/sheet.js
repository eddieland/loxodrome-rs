// Budget in rows at the smaller printable height (Letter). A rule heading
// takes one row. Don't leave one fault by itself after a page break.
function pages(rows, name) {
  const result = [];
  let space = 0;
  for (const group of Map.groupBy(rows,f=>f.rule).values()) {
    while (group.length) {
      if (space<3) {
        result.push({name,groups:[]});
        space=14;
      }
      let take = Math.min(space-1,group.length);
      if (take===group.length-1 && take>2) take--;
      result.at(-1).groups.push(group.splice(0,take));
      space-=take+1;
    }
  }
  return result;
}
const sheets = pages(sets.Findings.filter(f=>!f.row),"Findings");
// Use the space after a short final group for the rejected row and gaps.
if (sheets.at(-1).groups.flat().length>2) sheets.push({});
Object.assign(sheets.at(-1), {name:"Findings and gaps", notes:true});
sheets.push(...pages(sets.Trial,"Trial"),{name:"Passes"});
const checked = new Set();
const folio = n => String(n).padStart(2,"0");
const mark = f => html`<label><input type="checkbox" value="${f.type}-${f.number}" aria-label="Checked ${f.type} ${f.number}"></label>`;
const locationOf = f => f.plan ? f.plan.pin.map(x=>x.toFixed(exact?3:2)).join(" E  ")+" N" : "Unplaced";
function block(group) {
  const f = group[0];
  return html`<div class="rule"><h3>${f.label}</h3><code>${f.rule} v${version(f)}</code>
    <b>${cap(f.severity)}</b>
    <p>${f.action}${f.plan?.radius?" The circle marks the minimum.":""}</p></div>
    ${group.map(item=>html`<div class="fault" data-fault="${item.number}">
      <b class="num">${item.number}</b>
      <div class="place"><strong class="num">${ids(item)}</strong> ${item.area}
        <code>${locationOf(item)}</code></div>
      ${plan(item,true)}
      <span>${amount(item)}</span><span>${limit(item)}</span><strong>${delta(item)}</strong>
      ${mark(item)}</div>`)}`;
}
function exceptions() {
  return html`<div class="notes">
    ${sets.Findings.filter(f=>f.row).map(f=>html`<h3>Finding ${f.number} · Rejected row · ${f.severity}</h3>
      <code>${f.key}</code> ${mark(f)}<p>${summary(f)} ${next(f)}</p>`)}
    <h3>Gaps · no verdict</h3>
    ${sets.Gaps.map(f=>html`<div class="gap"><code>${f.key}</code><b>${cause(f)}</b><span>${next(f)}</span></div>`)}
    ${sets.Stopped.map(f=>html`<h3>Stopped · <code>${f.rule} v${version(f)}</code></h3>
      <p>${summary(f)} ${next(f)}</p>`)}
  </div>`;
}
function passes() {
  return html`<p>Only comparison keys were recorded. Trial passes are listed separately.</p>
    <div class="keys">${sets.Passes.map(f=>html`<code>${f.key}</code>`)}</div>
    <h3>Trial passes · ${trialPasses.length}</h3>
    <div class="keys">${trialPasses.map(f=>html`<code>${f.key}</code>`)}</div>`;
}
function sheet({name,groups,notes},i) {
  return html`<article id="s${i}" tabindex="-1">
    ${heading()}
    <div class="block"><h2>Inspection sheet · ${name}</h2>
      <b class="num">${folio(i+1)} / ${folio(sheets.length)}</b>
      <p>${count("error")} errors (${rejected.length} rejected row) · ${count("warning")} warnings · ${sets.Passes.length} passes</p>
      <p>${sets.Gaps.length} gaps (no verdict) · ${sets.Stopped.length} stopped · ${sets.Trial.length} trial findings excluded</p>
    </div>
    ${groups ? html`<div class="guide">North up · pins in metres east and north of the gate<span> · each plan fitted separately</span></div>
      <div class="fault labels"><b>No.</b><b>Subjects and pin</b><b>Plan</b><b>Measured</b><b>Limit</b><b>Difference</b><b>Check</b></div>
      ${groups.map(block)}` : ""}
    ${notes ? exceptions() : name==="Passes" ? passes() : ""}
    <footer><span>Checked by</span><span>Date</span><code>${park} · ${folio(i+1)}</code></footer>
  </article>`;
}
put(document.body,html`<nav aria-label="Sheet controls">
  <select id="jump" aria-label="Go to sheet">
    <option value="">Go to sheet</option>
    ${sheets.map(({name,groups},i)=>html`<option value="${i}">${folio(i+1)} · ${name} ${groups?groups[0][0].number+"–"+groups.at(-1).at(-1).number:""}</option>`)}
  </select>${units}<button id="print">Print</button></nav><main></main>`);
function render() {
  put($("main"),sheets.map(sheet));
  for (const box of document.querySelectorAll("input")) box.checked = checked.has(box.value);
}
render();
$("main").onchange = ({target}) => target.checked ? checked.add(target.value) : checked.delete(target.value);
$("#jump").onchange = ({target})=>{
  if (target.value==="") return;
  const page = $("#s"+target.value);
  page.focus({preventScroll:true});
  page.scrollIntoView();
  target.value="";
};
$("#units").onclick = e=>{
  exact=!exact;
  e.target.setAttribute("aria-pressed",exact);
  render();
};
$("#print").onclick = ()=>window.print();
