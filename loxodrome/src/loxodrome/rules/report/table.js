const compact = matchMedia("(max-width:970px)");
compact.onchange=()=>!fatal && refresh(false);
narrow.onchange=()=>!fatal && refresh(false);
let sortKey = "number", direction = 1;
const columns = {...(embedded?{severity:"Level"}:{number:"#"}), subjects:"Subjects", kind:"Kind", measured:"Measured", limit:"Limit", off:"Difference"};
const sortValue = f => sortKey==="limit"?f.limit?.value : sortKey==="subjects"?ids(f):f[sortKey];
function compare(a,b) {
  const x=sortValue(a), y=sortValue(b);
  return direction * (x < y ? -1 : x > y ? 1 : 0);
}
function schemaResult(f) {
  if (embedded) return f.rejected ? "Rejected" : f.property;
  return "Row "+f.row+(f.rejected?" rejected":" · "+f.property);
}
function renderList(rows,groups) {
  const allClosed = rows.length && !shown.length;
  put($("#total"),html`${rows.length===sets[section].length ? "" : rows.length+" matches "}
    <button class="jump" id="fold" aria-label="${allClosed?"Expand":"Collapse"} all rules">${allClosed?"Expand":"Collapse"} all</button>`);
  $("#fold").hidden = !rows.length;
  $("#fold").onclick = () => {
    if (allClosed) folded.clear();
    else for (const f of rows) folded.add(f.rule);
    refresh(false);
    $("#fold").focus();
  };
  const heads = Object.entries(columns).slice(0,section==="Findings"||section==="Trial"?6:3);
  const head = heads.map(([key,label])=>{
    const active = key===sortKey;
    return html`<th aria-sort="${active?(direction>0?"ascending":"descending"):"none"}"><button data-sort="${key}"
      title="Sort within each rule by ${label}">${label}${active?(direction>0?" ↑":" ↓"):""}</button></th>`;
  });
  let offset = 0, index = 0;
  const bodies = [...groups].map(([rule,members])=>{
    const f = members[0], collapsed = folded.has(rule), begin = offset;
    if (!collapsed) offset+=members.length;
    if (offset<=start && !collapsed || begin>=start+batch) return "";
    const mixed = members.some(g=>level(g)!==level(f));
    const i=index++, first=Math.max(0,start-begin);
    const data = collapsed ? [] : members.slice(first,start+batch-begin).map((item,j)=>{
      const pos = begin+first+j;
      return html`<tr tabindex="-1" data-pos="${pos}" aria-label="${resultLabel(item)}, ${item.rule}, ${full(item)}, ${summary(item)}">
        <td class="${item.severity}">${embedded?level(item):item.number}</td><td>${ids(item)||"—"}${mixed && !embedded?html` <small class="${item.severity}">${level(item)}</small>`:""}</td><td>${item.kind||"—"}</td>
        ${item.limit ? html`<td>${reading(item)}</td><td>${limit(item)}${several.has(rule)?html`<br><small>${item.limit.name}</small>`:""}</td><td>${delta(item)}</td>` :
          html`<td colspan="3">${item.row ? schemaResult(item) : item.why?"Stopped":cause(item)||passText(item)||"Passed"}</td>`}
      </tr>`;
    });
    return html`<tbody><tr class="group"><th colspan="${compact.matches?5:6}"><button data-group="${rule}" data-index="${i}" aria-expanded="${!collapsed}">
      <span class="caret">${collapsed?"▸":"▾"}</span> ${title(f)} <code>${rule && f.label!==rule ? rule : ""}${f.limit && !f.unit ? " · "+limitNames(members) : ""}</code>
      <span class="num">${included(members.length,ruleSize(rule))}</span>
      <span class="status ${f.severity}">${mixed?"Mixed":level(f)}</span></button></th></tr>${data}</tbody>`;
  });
  put($("#list"),html`<table aria-label="${section} by rule"><thead><tr>${head}${heads.length===3?html`<th colspan="3">Result</th>`:""}</tr></thead>${bodies}</table>`);
  for (const b of document.querySelectorAll("[data-sort]")) b.onclick = () => {
    direction = sortKey === b.dataset.sort ? -direction : b.dataset.sort==="off"?-1:1;
    sortKey = b.dataset.sort;
    selected = shown.filter(f=>f.rule===selected?.rule).sort(compare)[0];
    refresh(false);
    $(`[data-sort="${sortKey}"]`).focus({preventScroll:true});
  };
}
function locationRows(f) {
  const note = f.no_place ? html`<p>No map pin. The kinds in this key have no geometry.</p>` : "";
  if (!f.plan) return note;
  const {places,ends,pin} = f.plan;
  const offsetsHelp = local && pin && places.length>1;
  const pinAtOrigin = offsetsHelp && ends[0].every(x=>x===0);
  return html`${note}<h3>Longitude, latitude</h3><dl>${places.map(([name,pt],i)=>
    html`<dt>${i===0 && pinAtOrigin ? name+" (origin)" : name}</dt><dd>${degrees(pt)}${offsetsHelp && !(i===0 && pinAtOrigin)?html`<br>${offsets(ends[i])}`:""}</dd>`)}
    ${offsetsHelp && !pinAtOrigin?html`<dt>Origin</dt><dd>${degrees(origin)}</dd>`:""}</dl>`;
}
function detail(f,focus,open) {
  const panel = $("aside");
  panel.scrollTop = 0;
  if (!f) {
    panel.classList.remove("expanded");
    $("#results").inert = false;
    put(panel,html`<p class="empty">${folded.size?"Open a rule to inspect its results.":"No result selected."}</p>`);
    return;
  }
  const links = sets.Findings.filter(g=>g!==f && (g.key===f.cause || f.subjects.some(id=>g.subjects.includes(id))));
  links.sort((a,b)=>Number(b.key===f.cause)-Number(a.key===f.cause));
  const expanded = narrow.matches && (open || panel.classList.contains("expanded"));
  panel.classList.toggle("expanded",expanded);
  put(panel,html`<button id="expand" aria-expanded="${expanded}">${expanded?"Back to list":html`<b>${ids(f)||f.rule}</b> ${f.limit ? delta(f) : level(f)} <span>Inspect ↑</span>`}</button>
    <div id="inspection">
      ${controls(f)}
      <h2>${f.subjects.length ? full(f) : title(f)}</h2>
      ${f.limit ? html`<p class="comparison">${reading(f)} <span>${showName(f)?f.limit.name:"Limit"}</span> ${limit(f)}
        <strong>${delta(f)}</strong></p>` : html`<p>${summary(f)}</p>`}
      ${plan(f)}
      ${next(f)?html`<p class="action">${next(f)}</p>`:""}
      ${locationRows(f)}
      <details><summary>Rule and source</summary><dl>
      ${f.key?html`<dt>Key</dt><dd>${f.key}</dd>`:""}
      ${f.limit?html`<dt>Limit</dt><dd>${[f.limit.name,f.limit.upper?.name].filter(Boolean).join(", ")}</dd>
        ${f.limit.alternatives.length?html`<dt>Also possible</dt><dd>${f.limit.alternatives.join(", ")}</dd>`:""}
        ${[f.limit,f.limit.upper].filter(Boolean).map(l=>Object.entries(l.where).map(([k,v])=>
          html`<dt>${f.limit.upper?l.name+" · ":""}${k}</dt><dd>${JSON.stringify(v)}</dd>`))}`:""}
      ${f.row?html`<dt>${f.kind} row ${f.row}</dt><dd>${f.property}</dd>
        <dt>Found</dt><dd>${JSON.stringify(f.found)}</dd><dt>Expected</dt><dd>${f.expected}</dd>`:""}
      ${f.cause?html`<dt>Cause</dt><dd>${f.cause}</dd>`:""}
      ${f.missing?.length?html`<dt>Missing IDs</dt><dd>${f.missing.join(", ")}</dd>`:""}
      ${f.row?"":f.subjects.map(id=>byId.get(id)).filter(Boolean).map(t=>html`<dt>${t.id}</dt>
        <dd>${t.kind} row ${t.row}</dd>`)}
      </dl>${f.kind?html`<p>${get(about,f.kind)}</p>`:""}</details>
      ${links.length?html`<h3>Related findings${omitted?" in sample":""}${links.length>30?" · 30 of "+links.length:""}</h3>${links.slice(0,30).map(g=>html`<button class="related" data-link="${g.number}">
        <code>${embedded?level(g):g.number}</code> ${g.label} <code>${ids(g)}</code></button>`)}`:""}
    </div>`);
  $("#results").inert = expanded;
  bindSteps();
  $("#expand").onclick = () => toggle(!expanded);
  for (const link of document.querySelectorAll("[data-link]")) link.onclick = () => openSet("Findings",sets.Findings[link.dataset.link-1]);
  if (expanded && (open||focus)) $("#expand").focus();
}
function toggle(on) {
  $("aside").classList.toggle("expanded",on);
  detail(selected,false,on);
  (on ? $("#expand") : $("#list [aria-current]"))?.focus();
}
document.addEventListener("keydown",e=>{
  if (e.key==="Escape" && $("aside").classList.contains("expanded")) toggle(false);
  if (!onMap && e.target.matches("[data-pos]") && ["Enter"," "].includes(e.key)) {
    e.preventDefault();
    if (narrow.matches) toggle(true);
    else $("#inspection button:enabled")?.focus();
  }
});
