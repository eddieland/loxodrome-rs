const land = [...byId.values()];
const bounds = land.flatMap(t=>t.points);
let width, height, view, home, clusters, scope;

function renderList(rows,reset) {
  if (reset) {
    scope = null;
    view = home;
  }
  if (scope) shown = rows.filter(f=>scope.includes(f));
  // Read the overview one cluster at a time. Retain that order while
  // zooming, so moving the map never moves a list entry under a finger.
  else if (home) {
    const overview = group(project(home,width,height));
    shown = overview.flatMap(c=>c.items).concat(rows.filter(f=>!f.plan));
  }
  const located = shown.filter(f=>f.plan).length;
  put($("#key"),located ? html`${section==="Findings" ? html`<span class="error">■ Error</span><span class="warning">▲ Warning</span>` : section}
    <span>Numbers count results</span>` : "No pins");
  put($("#notice"),notice());
  bindNotice();
  $("#where").hidden = !scope;
  $("#total").textContent = `${located} on plan` + (shown.length>located ? ` · ${shown.length-located} unplaced` : "");
  put($("#list"),shown.map((f,i)=>html`<button tabindex="-1" data-pos="${i}">
    <span class="num">${f.number}</span>
    <span><b class="mono">${ids(f)||f.rule}</b> <span class="sub">${f.area}</span><small>${title(f)}</small></span>
    <span class="result"><span class="${f.severity}">${level(f)}</span>
    <code>${f.limit ? delta(f) : cause(f)||""}</code></span>
  </button>`));
}
function detail(f,focus) {
  if (focus && f?.plan) focusOn([f]);
  else if (focus) view=home;
  $("#focus").disabled = !f?.plan;
  const hint = f?.plan ? html`<span>${f.area} · ${f.at?"":"Start "} ${f.plan.pin[0].toFixed(exact?3:2)} m E, ${f.plan.pin[1].toFixed(exact?3:2)} m N</span>` : "No map position";
  $("#detail").scrollTop=0;
  put($("#detail"),!f ? "No result selected." : html`
    ${f.plan ? plan(f,true) : ""}
    <div>
      <div class="line"><strong class="${f.severity}">${level(f)} ${f.number}</strong>
        <code>${f.key||f.rule}</code></div>
      <h2>${f.subjects.length ? cap(full(f)) : "Failed example"}</h2>
      <div class="sub">${hint}</div>
    </div>
    <div>${f.limit?html`<b class="num">${summary(f)}</b>` : f.type==="Pass"?"":html`<b>${summary(f)}</b>`}
      <p>${next(f)}</p></div>`);
  draw();
}
function focusOn(items) {
  const points = items.flatMap(f=>f.plan?.extent || []);
  if (points.length) view = fit(points,width,height,Math.min(width/5,height/5,84));
}
function resetMap() {
  if (scope) refresh();
  view = home;
  draw();
}

// Keep the cluster on a real pin. Nearest visible neighbours can change
// with zoom, coincident entries can always be separated in the list.
function group(to) {
  const groups = [];
  for (const f of shown) {
    if (!f.plan) continue;
    const [x,y] = to(f.plan.pin);
    if (x<0 || x>width || y<0 || y>height) continue;
    const close = groups.find(c=>Math.hypot(c.x-x,c.y-y)<(narrow.matches ? 36 : 39));
    if (close) close.items.push(f);
    else groups.push({x,y,items:[f]});
  }
  return groups;
}
function marker({x,y,items},i) {
  const active = items.includes(selected);
  const severity = items.some(f=>f.severity==="error") ? "error" : items[0].severity || "neutral";
  const n = items.length, unit = n===1?6:11;
  const r = unit + (n>99 ? 4 : n>9 ? 2:0);
  const warning = severity==="warning";
  const desc = n===1 ? `${level(items[0])} ${items[0].number} · ${ids(items[0])}` : `Show ${n} results here`;
  return html`<g transform="translate(${x} ${y})" class="marker ${active?"active":severity}" data-group-index="${i}">
    <title>${desc}</title>
    <circle r="18" fill="transparent"/>
    ${active ? html`<circle r="17" class="ring"/>` : ""}
    ${warning ? path([[0,-r*1.35],[r*1.24,r],[-r*1.24,r]],"symbol",true) :
      html`<rect class="symbol" x="${-r}" y="${-r}" width="${2*r}" height="${2*r}"/>`}
    ${n>1 ? text([0,warning?6:4],n) : ""}
  </g>`;
}
function areaNames(to) {
  const [x,y] = to([0,0]);
  const gate = text([x+27,y+5],"Gate","place");
  if (width<650) return "";
  return [gate,...map.corner.slice(1).map((a,i)=>{
    const pts = land.filter(t=>t.corner===a.id).flatMap(t=>t.points.map(to));
    const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);
    const mid = vs => (Math.min(...vs)+Math.max(...vs))/2;
    const labels = [[Math.max(45,Math.min(...xs)-64),mid(ys)],
      [mid(xs),Math.min(...ys)-23],[Math.min(width-48,Math.max(...xs)+60),mid(ys)],
      [mid(xs),Math.max(...ys)+34]];
    return text(labels[i],a.id.replaceAll("_"," "),"place");
  })];
}
function draw() {
  if (!view) return;
  const svg = $("#drawing"), to = project(view,width,height);
  const visible = t => {
    const ps = t.points.map(to);
    return ![0,1].some(i=>ps.every(p=>p[i]<-10) || ps.every(p=>p[i]>[width,height][i]+10));
  };
  const things = selected?.plan?.things || [];
  const close = view.k > home.k*2.7;
  svg.classList.toggle("overview",!close);
  clusters = group(to);
  const chosen = selected?.plan;
  // The overview has a separate enlarged plan. At working scale keep other
  // marks away from this dimension. The list still has every occurrence.
  const obstacles = [];
  const symbols = clusters.map((c,i)=>{
    if (close && ((c.x>width-46 && c.y<56) || (c.x<155 && c.y>height-36))) return "";
    if (chosen && close && (c.items.includes(selected) || chosen.ends.some(p=>{
      const [x,y] = to(p);
      return Math.hypot(c.x-x,c.y-y)<27;
    }))) return "";
    obstacles.push([c.x,c.y,15,15]);
    return marker(c,i);
  });
  put(svg,html`${grid(view,width,height)}
    ${land.filter(t=>visible(t)&&!things.includes(t)).map(t=>shape(t,to,"survey"))}
    ${things.map(t=>shape(t,to,"subject"))}
    ${view===home ? areaNames(to) : ""}
    ${symbols}
    ${chosen && close ? [measure(selected,to,view.k),labels(selected,to,width,height,obstacles)] : ""}
    ${scaleBar(view.k,width,height)}`);
}
function zoom(factor,x=width/2,y=height/2) {
  const k=Math.min(900,Math.max(home.k,view.k*factor)), a=1/view.k-1/k;
  view = k===home.k ? home : {x:view.x+(x-width/2)*a, y:view.y-(y-height/2)*a,k};
  draw();
}
function pan(dx,dy) {
  view = {...view,x:view.x-dx/view.k,y:view.y+dy/view.k};
  draw();
}
function inspect(i) {
  const {items} = clusters[i];
  if (items.length>1) {
    scope = items;
    selected = items[0];
    focusOn(items);
    refresh(false);
  } else choose(items[0],true);
}

mount(html`<section id="plot" aria-label="Park plan">
  <div id="bar">
    <button id="plus" aria-label="Zoom in">+</button><button id="minus" aria-label="Zoom out">−</button>
    <button id="fit">Whole park</button><button id="focus">Zoom to result</button>
    <div id="key"></div>
  </div>
  <div id="frame"><svg id="drawing" role="img" tabindex="0" aria-label="Park plan, north up. Arrow keys pan, plus and minus zoom, zero resets. Choose a result from the list to inspect it."></svg></div>
  <div id="detail" aria-live="polite"></div>
</section>
<section id="results" aria-label="Results on plan">
  ${filters}<button id="where" hidden>Clear map selection</button><div id="list"></div><footer id="notice"></footer>
</section>`);
const svg = $("#drawing");
new ResizeObserver(()=>{
  width=svg.clientWidth;
  height=svg.clientHeight;
  if (!width || !height) return;
  const first = !home;
  const overview = view===home;
  home=fit(bounds,width,height,Math.min(width<650?28:48,height*.12));
  if (overview) view=home;
  if (first) refresh(false);
  else draw();
}).observe(svg);
$("#plus").onclick=()=>zoom(1.6);
$("#minus").onclick=()=>zoom(1/1.6);
$("#focus").onclick=()=>{focusOn([selected]);draw();};
$("#fit").onclick=$("#where").onclick=resetMap;
svg.onkeydown=e=>{
  const action = {ArrowLeft:()=>pan(60,0),ArrowRight:()=>pan(-60,0),ArrowUp:()=>pan(0,60),ArrowDown:()=>pan(0,-60),
    "+":()=>zoom(1.6),"=":()=>zoom(1.6),"-":()=>zoom(1/1.6),"0":resetMap}[e.key];
  if (action) {e.preventDefault();action();}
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
svg.onpointerdown=e=>{
  if (e.button!==0) return;
  const i = e.target.closest("[data-group-index]")?.dataset.groupIndex;
  tap = !touches.size && i!==undefined ? {i,x:e.clientX,y:e.clientY} : null;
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
  if (tap && clusters[tap.i]) inspect(tap.i);
  tap=null;
};
svg.onlostpointercapture=e=>{touches.delete(e.pointerId);tap=null;};
