const bounds = land.flatMap(t=>t.points).concat(all.flatMap(f=>f.plan?.ends||[]));
let width, height, view, home, clusters, scope;

function mapRows(rows,reset) {
  if (reset) view = home;
  if (scope || !home) return rows;
  const overview = group(project(home,width,height),rows);
  return overview.flatMap(c=>c.items).concat(rows.filter(f=>!f.plan?.pin));
}
function renderMapList() {
  const located = shown.filter(f=>f.plan).length;
  put($("#key"),shown.some(f=>f.plan?.pin) ? html`${section==="Findings" ? html`${levels.filter(s=>count(s)).map(s=>html`<span class="${s}">${s==="warning"?"▲":"■"} ${cap(s)}</span>`)}` : section}
    <span>Cluster counts</span>` : "No pins");
  $("#total").textContent = `${located} on plan` + (shown.length>located ? ` · ${shown.length-located} unplaced` : "");
  put($("#list"),shown.slice(start,start+batch).map((f,i)=>html`<button tabindex="-1" data-pos="${start+i}">
    <span class="num">${embedded?"":f.number}</span>
    <span><b class="mono">${ids(f)||f.rule}</b> <span class="sub">${f.kind}</span><small>${title(f)}</small></span>
    <span class="result"><span class="${f.severity}">${level(f)}</span>
    <code>${f.limit ? delta(f) : cause(f)||""}</code></span>
  </button>`));
}
function mapDetail(f,focus) {
  if (focus && f?.plan) focusOn([f]);
  else if (focus) view=home;
  $("#focus").disabled = !f?.plan;
  const hint = f?.no_place ? "No map pin" : f?.plan?.pin ? (f.at?"Pin":"Subject start")+" · "+degrees(f.plan.places[0][1]) : "No map position";
  $("#detail").scrollTop=0;
  put($("#detail"),!f ? "No result selected." : html`
    ${f.plan ? plan(f,true) : ""}
    <div>
      <div class="line"><strong class="${f.severity}">${resultLabel(f)}</strong>
        <code>${f.key||f.rule}</code></div>
      <h2>${f.subjects.length ? full(f) : title(f)}</h2>
      <div class="sub">${hint}</div>
      ${shownWithoutPin(f)}
    </div>
    <div>${f.limit?html`<b class="num">${summary(f)}</b>${showName(f)?html` <code>${f.limit.name}</code>`:""}` : f.type==="Pass" && !f.readings?"":html`<b>${summary(f)}</b>`}
      ${next(f)?html`<p>${next(f)}</p>`:""}</div>`);
  draw();
}
function focusOn(items) {
  const plans = items.map(f=>f?.plan).filter(Boolean);
  const shapes = new Set(plans.flatMap(p=>p.things));
  const points = plans.flatMap(p=>p.ends).concat([...shapes].flatMap(t=>t.points));
  if (points.length) view = {...fit(points,width,height,Math.min(width/5,height/5,84)),focused:items.length===1};
}
function resetMap() {
  if (scope) refresh();
  view = home;
  draw();
}

// Keep the cluster on a real pin. Nearest visible neighbours can change
// with zoom, coincident entries can always be separated in the list.
function group(to,rows=shown) {
  const groups = [], cells = new Map();
  const step = narrow.matches ? 36 : 39, columns=Math.ceil(width/step)+3;
  for (const f of rows) {
    if (!f.plan?.pin) continue;
    const [x,y] = to(f.plan.pin);
    if (x<0 || x>width || y<0 || y>height) continue;
    const cell = Math.floor(x/step)+columns*Math.floor(y/step);
    let close;
    for (let i=-1;i<=1 && !close;i++) for (let j=-1;j<=1 && !close;j++) {
      close = cells.get(cell+i+j*columns)?.find(c=>(c.x-x)**2+(c.y-y)**2<step**2);
    }
    if (close) close.items.push(f);
    else {
      const c = {x,y,items:[f]};
      if (!cells.has(cell)) cells.set(cell,[]);
      cells.get(cell).push(c);
      groups.push(c);
    }
  }
  return groups;
}
function marker({x,y,items},i) {
  const active = items.includes(selected);
  const severity = levels.find(s=>items.some(f=>f.severity===s)) || "neutral";
  const n = items.length, unit = n===1?6:11;
  const r = unit + Math.max(0,String(n).length-1)*2.5;
  const warning = severity==="warning";
  const desc = n===1 ? `${resultLabel(items[0])} · ${ids(items[0])}` : `Show ${n} results here`;
  return html`<g transform="translate(${x} ${y})" class="marker ${active?"active":severity}" data-group-index="${i}">
    <title>${desc}</title>
    <circle r="18" fill="transparent"/>
    ${active ? html`<circle r="17" class="ring"/>` : ""}
    ${warning ? path([[0,-r*1.35],[r*1.24,r],[-r*1.24,r]],"symbol",true) :
      html`<rect class="symbol" x="${-r}" y="${-r}" width="${2*r}" height="${2*r}"/>`}
    ${n>1 ? text([0,warning?6:4],n) : ""}
  </g>`;
}
function draw() {
  if (!view || !onMap) return;
  const svg = $("#drawing"), to = project(view,width,height);
  if (!bounds.length) {
    put(svg,text([width/2,height/2],"No map positions"));
    return;
  }
  const things = selected?.plan?.things || [];
  const close = view.focused || view.k > home.k*2.7;
  svg.classList.toggle("overview",!close);
  clusters = group(to);
  const chosen = selected?.plan;
  // The overview has a separate enlarged plan. At working scale keep other
  // marks away from this dimension. The list still has every occurrence.
  const obstacles = [];
  const symbols = clusters.map((c,i)=>{
    if (close && ((c.x>width-46 && c.y<56) || (c.x<155 && c.y>height-36))) return "";
    if (chosen?.pin && close && (c.items.includes(selected) || chosen.ends.some(p=>{
      const [x,y] = to(p);
      return Math.hypot(c.x-x,c.y-y)<27;
    }))) return "";
    obstacles.push([c.x,c.y,15,15]);
    return marker(c,i);
  });
  put(svg,html`${grid(view,width,height)}
    ${surroundings(backdrop(view,width,height,things,-10),to,"survey")}
    ${things.map(t=>shape(t,to,"subject"))}
    ${chosen && (close || !chosen.pin) ? [measure(selected,to),labels(selected,to,width,height,obstacles)] : ""}
    ${symbols}
    ${scaleBar(view.k,width,height)}`);
}
function zoom(factor,x=width/2,y=height/2) {
  const k=Math.min(900,Math.max(home.k,view.k*factor)), a=1/view.k-1/k;
  view = k===home.k ? home : {x:view.x+(x-width/2)*a, y:view.y-(y-height/2)*a,k};
  scheduleDraw();
}
let pending = false;
function scheduleDraw() {
  if (pending) return;
  pending = true;
  requestAnimationFrame(()=>{pending=false;draw();});
}
function pan(dx,dy) {
  view = {...view,x:view.x-dx/view.k,y:view.y+dy/view.k};
  scheduleDraw();
}
function inspect(items) {
  if (items.length>1) {
    scope = new Set(items);
    if (!scope.has(selected)) selected = items[0];
    focusOn(items);
    refresh(false);
  } else choose(items[0],true);
}

mount(html`<section id="plot" aria-label="Plan">
  <div id="bar">
    <button id="plus" aria-label="Zoom in">+</button><button id="minus" aria-label="Zoom out">−</button>
    <button id="fit">Whole map</button><button id="focus">Zoom to result</button>
    <div id="key"></div>
  </div>
  <div id="frame"><svg id="drawing" role="img" tabindex="0" aria-label="Plan, north up. Arrow keys pan, plus and minus zoom, zero resets. Choose a result from the list to inspect it."></svg></div>
  <div id="detail" aria-live="polite"></div>
</section>
<section id="results" aria-label="Results">
  ${filters}<button id="where" hidden>Clear map selection</button><div id="pager" hidden></div><div id="list"></div>
  <footer><div id="notice"></div><span>↑ ↓ Select &nbsp; / Find</span></footer>
</section><aside aria-label="Selected result" aria-live="polite"></aside>`);
if (fatal) return;
const svg = $("#drawing");
if (!bounds.length) {
  for (const button of document.querySelectorAll("#bar button")) button.disabled=true;
  svg.setAttribute("aria-label","No map positions");
}
function resize(paint=true) {
  if (!onMap) return;
  width=svg.clientWidth;
  height=svg.clientHeight;
  if (!width || !height) return;
  const overview = !home || view===home;
  home=fit(bounds,width,height,Math.min(50,width*.15,height*.23));
  if (overview) view=home;
  if (paint) draw();
}
new ResizeObserver(()=>{
  if (width!==svg.clientWidth || height!==svg.clientHeight) resize();
}).observe(svg);
$("#plus").onclick=()=>zoom(1.6);
$("#minus").onclick=()=>zoom(1/1.6);
$("#focus").onclick=()=>{focusOn([selected]);draw();};
$("#fit").onclick=$("#where").onclick=resetMap;
svg.onkeydown=e=>{
  const action = {ArrowLeft:()=>pan(60,0),ArrowRight:()=>pan(-60,0),ArrowUp:()=>pan(0,60),ArrowDown:()=>pan(0,-60),
    "+":()=>zoom(1.6),"=":()=>zoom(1.6),"-":()=>zoom(1/1.6),"0":resetMap}[e.key];
  if (typeof action==="function") {e.preventDefault();action();}
};
svg.addEventListener("wheel",e=>{
  e.preventDefault();
  const box = svg.getBoundingClientRect();
  zoom(Math.exp(-Math.sign(e.deltaY)*.19),e.clientX-box.left,e.clientY-box.top);
},{passive:false});

const touches = new Map();
let tap;
const pair = () => {
  const [a,b] = touches.values();
  return {mid:midpoint(a,b),dist:Math.hypot(a[0]-b[0],a[1]-b[1])};
};
function resultsAt(e) {
  // Touch can target a nearby marker even when the finger is on a witness.
  // Compare the centres of the drawn circles that the contact reaches.
  const diameter = Math.max(e.width,e.height);
  const reach = diameter>1 ? diameter/2 : 0;
  const markers = [];
  let nearest;
  for (const dot of svg.querySelectorAll(".end,.marker > circle:first-of-type")) {
    const i = dot.parentNode.dataset.groupIndex;
    const pin = i!==undefined;
    const box = dot.getBoundingClientRect();
    const x = box.x+box.width/2, y = box.y+box.height/2;
    const distance = Math.hypot(e.clientX-x,e.clientY-y);
    const stroke = pin ? 0 : parseFloat(getComputedStyle(dot).strokeWidth);
    if (distance>reach+(box.width+stroke)/2) continue;
    const hit = {x,y,distance,items:pin ? clusters[i].items : null};
    if (pin) markers.push(hit);
    if (!nearest || distance<nearest.distance || (pin && distance===nearest.distance)) nearest = hit;
  }
  if (!nearest) return null;
  if (nearest.items) return nearest.items;
  // Chromium can round coincident centres differently. Check for a marker
  // at the nearest witness, even if another marker is closer to the tap.
  const same = markers.find(m=>Math.hypot(m.x-nearest.x,m.y-nearest.y)<1);
  return same ? same.items : [selected];
}
svg.onpointerdown=e=>{
  if (e.button!==0) return;
  const items = !touches.size && resultsAt(e);
  tap = items ? {items,x:e.clientX,y:e.clientY} : null;
  svg.setPointerCapture(e.pointerId);
  touches.set(e.pointerId,[e.clientX,e.clientY]);
};
svg.onpointermove=e=>{
  const prev = touches.get(e.pointerId);
  if (!prev) return;
  const x=e.clientX,y=e.clientY;
  if (tap && Math.hypot(x-tap.x,y-tap.y)<5) return;
  tap=null;
  const before=touches.size===2 && pair();
  touches.set(e.pointerId,[x,y]);
  if (before) {
    const after=pair(),box=svg.getBoundingClientRect();
    zoom(after.dist/(before.dist||1),before.mid[0]-box.left,before.mid[1]-box.top);
    pan(after.mid[0]-before.mid[0],after.mid[1]-before.mid[1]);
  } else pan(x-prev[0],y-prev[1]);
};
svg.onpointerup=e=>{
  touches.delete(e.pointerId);
  if (tap) inspect(tap.items);
  tap=null;
};
svg.onlostpointercapture=e=>{touches.delete(e.pointerId);tap=null;};
