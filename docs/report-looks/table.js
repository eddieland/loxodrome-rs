const compact = matchMedia("(max-width:970px)");
compact.onchange=()=>refresh(false);
narrow.onchange=()=>refresh(false);
let sortKey = "number", direction = 1;
const columns = {number:"#", subjects:"Subjects", area:"Area", measured:"Measured", limit:"Limit", off:"Difference"};
const sortValue = f => sortKey==="limit"?f.limit?.value : sortKey==="subjects"?ids(f):f[sortKey];
function compare(a,b) {
  const x=sortValue(a), y=sortValue(b);
  return direction * (x < y ? -1 : x > y ? 1 : 0);
}
function renderList(rows) {
  const allClosed = rows.length && !shown.length;
  put($("#total"),html`${rows.length===sets[section].length ? "" : rows.length+" matches "}
    <button class="jump" id="fold" aria-label="${allClosed?"Expand":"Collapse"} all rules">${allClosed?"Expand":"Collapse"} all</button>`);
  $("#fold").hidden = !rows.length;
  $("#fold").onclick = () => {
    if (allClosed) folded.clear();
    else for (const f of rows) folded.add(f.rule);
    refresh();
    $("#fold").focus();
  };
  put($("#notice"),notice());
  bindNotice();
  const heads = Object.entries(columns).slice(0,section==="Findings"||section==="Trial"?6:3);
  const head = heads.map(([key,label])=>{
    const active = key===sortKey;
    return html`<th aria-sort="${active?(direction>0?"ascending":"descending"):"none"}"><button data-sort="${key}"
      title="Sort within each rule by ${label}">${label}${active?(direction>0?" ↑":" ↓"):""}</button></th>`;
  });
  const groups = [...Map.groupBy(rows,f=>f.rule)];
  shown = [];
  const bodies = groups.map(([rule,members],i)=>{
    const f = members[0], collapsed = folded.has(rule);
    const data = collapsed ? [] : members.sort(compare).map(item=>{
      const pos = shown.push(item)-1;
      return html`<tr tabindex="-1" data-pos="${pos}" aria-label="${level(item)} ${item.number}, ${item.rule}, ${full(item)}, ${summary(item)}">
        <td>${item.number}</td><td>${ids(item)||"—"}</td><td>${item.area||"—"}</td>
        ${item.limit ? html`<td>${amount(item)}</td><td>${limit(item)}</td><td>${delta(item)}</td>` :
          html`<td colspan="3">${item.row ? "Row "+item.row+" rejected" : item.why?"Stopped in example":cause(item)||"Passed"}</td>`}
      </tr>`;
    });
    return html`<tbody><tr class="group"><th colspan="${compact.matches?5:6}"><button data-group="${rule}" data-index="${i}" aria-expanded="${!collapsed}">
      <span class="caret">${collapsed?"▸":"▾"}</span> ${title(f)} <code>${rule}</code>
      <span class="num">${members.length}</span>
      <span class="status ${f.severity}">${level(f)}</span></button></th></tr>${data}</tbody>`;
  });
  put($("#list"),html`<table aria-label="${section} by rule"><thead><tr>${head}${heads.length===3?html`<th colspan="3">Result</th>`:""}</tr></thead>${bodies}</table>`);
  for (const b of document.querySelectorAll("[data-sort]")) b.onclick = () => {
    direction = sortKey === b.dataset.sort ? -direction : b.dataset.sort==="off"?-1:1;
    sortKey = b.dataset.sort;
    selected = shown.filter(f=>f.rule===shown[0]?.rule).sort(compare)[0];
    refresh();
    $(`[data-sort="${sortKey}"]`).focus({preventScroll:true});
  };
}
function locationRows(f) {
  if (!f.plan) return "";
  const {pin,ends} = f.plan;
  const positions = f.rule==="post.clear" && ends[1] ? [["Post",ends[1]],["Nearest point",pin]] :
    [[f.at?"Pin":"Subject start",pin],...(ends[1]?[["Other end",ends[1]]]:[])];
  return html`<h3>${f.area} · from the gate</h3><dl>${positions.map(([name,[x,y]])=>
    html`<dt>${name}</dt><dd>${x.toFixed(3)} m E &nbsp;${y.toFixed(3)} m N</dd>`)}</dl>`;
}
function detail(f,focus,open) {
  const panel = $("aside");
  panel.scrollTop = 0;
  if (!f) {
    panel.classList.remove("expanded");
    $("section").inert = false;
    put(panel,html`<p class="empty">${folded.size?"Open a rule to inspect its results.":"No result selected."}</p>`);
    return;
  }
  const links = sets.Findings.filter(g=>g!==f && (g.key===f.cause || f.subjects.some(id=>g.subjects.includes(id))));
  const expanded = narrow.matches && (open || panel.classList.contains("expanded"));
  panel.classList.toggle("expanded",expanded);
  put(panel,html`<button id="expand" aria-expanded="${expanded}">${expanded?"Back to list":html`<b>${ids(f)||f.rule}</b> ${f.limit ? delta(f) : level(f)} <span>Inspect ↑</span>`}</button>
    <div id="inspection">
      ${controls(f)}
      <h2>${f.subjects.length ? cap(full(f)) : "Stopped in an example"}</h2>
      ${f.limit ? html`<p class="comparison">${amount(f)} <span>${f.diff<0?"under":"over"}</span> ${amount(f,f.limit.value)}
        <strong>${delta(f)}</strong></p>` : html`<p>${summary(f)}</p>`}
      ${plan(f)}
      ${f.plan?.radius ? html`<p class="sub legend">Dashed circle · ${amount(f,f.limit.value)} minimum clearance</p>`:""}
      <p class="action">${next(f)}</p>
      ${locationRows(f)}
      <details><summary>Rule and position</summary><dl>
      ${f.key?html`<dt>Key</dt><dd>${f.key}</dd>`:""}
      ${f.limit?html`<dt>Limit</dt><dd>${f.limit.name}</dd>
        ${Object.entries(f.limit.where).map(([k,v])=>html`<dt>${k}</dt><dd>${v}</dd>`)}`:""}
      ${f.reason?html`<dt>Reason</dt><dd>${f.reason} · ${f.about}</dd>`:""}
      ${f.at?html`<dt>Longitude</dt><dd>${(f.at.lon_ndeg/1e9).toFixed(9)}°</dd><dt>Latitude</dt><dd>${(f.at.lat_ndeg/1e9).toFixed(9)}°</dd>`:""}
      ${f.why?html`<dt>Rule</dt><dd>${f.rule}</dd>`:""}</dl></details>
      ${f.why || f.detail ? html`<details><summary>Engine message</summary><p>${f.why||f.detail}</p></details>`:""}
      ${links.length?html`<h3>Related findings</h3>${links.map(g=>html`<button class="related" data-link="${g.number}">
        <code>${g.number}</code> ${g.label} <code>${ids(g)}</code></button>`)}`:""}
    </div>`);
  $("section").inert = expanded;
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
  if (e.target.matches("[data-pos]") && ["Enter"," "].includes(e.key)) {
    e.preventDefault();
    if (narrow.matches) toggle(true);
    else $("#inspection button:enabled")?.focus();
  }
});
mount(html`<section>${filters}<div id="list"></div>
  <footer><div id="notice"></div><span>↑ ↓ Select &nbsp; / Find</span></footer></section>
  <aside aria-label="Selected result" aria-live="polite"></aside>`);
