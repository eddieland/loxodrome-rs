// Metres east and north of the gate (0°, 0°). At that origin the Y and Z
// components of WGS84 ECEF are the two axes of the engine's tangent plane.
function xy([lon,lat]) {
  const rad = Math.PI / 180e9, e2 = 0.0066943799901413165, s = Math.sin(lat*rad);
  const r = 6378137 / Math.sqrt(1 - e2*s*s);
  return [r*Math.cos(lat*rad)*Math.sin(lon*rad), r*(1-e2)*s];
}
const spot = p => xy([p.lon_ndeg,p.lat_ndeg]);
for (const t of byId.values()) {
  const g = t.geometry;
  t.points = (t.kind === "post" ? [g] : g.shell || g).map(xy);
}
function fit(points,w,h,padding) {
  const extent = ns => [Math.min(...ns), Math.max(...ns)];
  const [x,u] = extent(points.map(p => p[0])), [y,v] = extent(points.map(p => p[1]));
  return {x:(x+u)/2,y:(y+v)/2,k:Math.min((w-2*padding)/Math.max(1,u-x),(h-2*padding)/Math.max(1,v-y))};
}
function project(view,w,h) {
  return ([x,y]) => [w/2+(x-view.x)*view.k,h/2-(y-view.y)*view.k];
}
const path = (points, cls, close = false) => html`<path class="${cls}" d="M${points.join("L")}${close?"Z":""}"/>`;
const dot = ([x,y],radius,cls) => html`<circle cx="${x}" cy="${y}" r="${radius}" class="${cls}"/>`;
const text = ([x,y],label,cls="") => html`<text x="${x}" y="${y}" class="${cls}">${label}</text>`;
function shape(t,to,cls) {
  const ps = t.points.map(to);
  return html`<g class="${cls} ${t.kind}">
    ${ps.length > 1 ? path(ps,"edge",t.kind === "pit") : ""}
    ${ps.map(p => dot(p,ps.length === 1 ? 4.5 : 2.6,"vertex"))}</g>`;
}
const midpoint = ([x,y],[u,v]) => [(x+u)/2,(y+v)/2];
function scaleBar(k,w,h) {
  const step = 10**Math.floor(Math.log10(85/k));
  const size = [5,2,1].find(n => n*k*step <= 85) * step;
  const len = size*k;
  return html`<g class="scale">
    <path d="M16 ${h-22}v6h${len}v-6M${w-23} 44V24l-5 10m5 -10l5 10"/>
    ${text([26+len,h-13], Number(size.toPrecision(3))+" m","left")}
    ${text([w-23,18],"N")}</g>`;
}

// The pin is not necessarily an endpoint of a distance. Only join positions
// known to be the ends of the same measurement for this rule.
function evidence(f) {
  const a = byId.get(f.subjects[0]);
  if (!a) return null;
  const things = f.subjects.map(id=>byId.get(id)).filter(Boolean);
  const pin = f.at ? spot(f.at) : a.points[0];
  const ends = [pin];
  let radius;
  if (f.limit) {
    const other = Object.values(f.shown)[0];
    if (other) ends.push(spot(other));
    if (f.rule === "post.clear") {
      ends.push(a.points[0]);
      radius = f.limit.value / 1000;
    }
    if (f.rule === "pit.sides") {
      const i = a.geometry.shell.findIndex(([x,y]) => x === f.at.lon_ndeg && y === f.at.lat_ndeg);
      if (i >= 0) ends.push(a.points[(i+1)%a.points.length]);
    }
    if (f.rule === "chute.ends") things.push(byId.get(a.into));
    if (f.rule === "slide.gap") things.push(...supports(a.posts[0]).filter(t=>t.id !== a.id).map(t=>byId.get(t.id)));
    if (f.rule === "post.passage") things.push(...supports(a.id).map(t=>byId.get(t.id)));
  }
  const extent = things.flatMap(t=>t.points).concat(ends);
  if (radius) {
    const [x,y] = a.points[0];
    extent.push([x-radius,y-radius],[x+radius,y+radius]);
  }
  return {things,pin,ends,radius,extent};
}
for (const f of [...Object.values(sets).flat(),...trialPasses]) f.plan = evidence(f);

function measure(f,to,k,small=false) {
  const {ends,radius} = f.plan;
  const [p,q] = ends.map(to);
  const parts = [];
  if (radius) parts.push(dot(q,radius*k,"minimum"));
  if (q) {
    parts.push(path([p,q],"distance"), dot(q,small?3:4,"end"));
  }
  parts.push(dot(p,small?3:5,"pin"));
  return parts;
}
// Place type after the marks, never move an endpoint to make room for it.
function labels(f,to,w,h,obstacles=[]) {
  const {ends,things} = f.plan;
  const [p,q] = ends.map(to);
  const used = [[w-23,25,14,24],[74,h-15,67,13],...obstacles];
  const reserve = ([x,y]) => used.push([x,y,7,7]);
  for (const t of things) t.points.map(to).forEach(reserve);
  reserve(p);
  if (q) {
    for (let i=1;i<=12;i++) reserve(p.map((x,j)=>x+(q[j]-x)*i/12));
  }
  function place([x,y],s,value=false) {
    if (x<0 || y<0 || x>w || y>h) return "";
    const half = s.length*(value?5.1:4.5)+3;
    const side = value && Math.abs(p[1]-q[1])>Math.abs(p[0]-q[0]);
    for (const d of [21,36,52,70]) {
      const above = [[x,y-d],[x,y+d]];
      const across = [[x+half+d-10,y],[x-half-d+10,y]];
      const options = side ? across.concat(above) : above.concat(across);
      for (const [u,v] of options) {
        if (u<half+4 || u>w-half-4 || v<14 || v>h-14) continue;
        if (used.some(([a,b,rx,ry])=>Math.abs(a-u)<rx+half && Math.abs(b-v)<ry+11)) continue;
        used.push([u,v,half,11]);
        return text([u,v+5],s,value?"reading":"");
      }
    }
    return "";
  }
  return [q ? place(midpoint(p,q),amount(f),true) : "",things.map(t=>place(to(t.points[0]),t.id))];
}
function grid(view,w,h) {
  const step = 10**Math.floor(Math.log10(95/view.k));
  const spacing = step * (view.k*step < 28 ? 5 : 1);
  const to = project(view,w,h);
  const first = ([x,y]) => [Math.ceil(x/spacing),Math.floor(y/spacing)];
  const [a,b] = first([view.x-w/(2*view.k),view.y+h/(2*view.k)]);
  let lines = "";
  for (let i=a;to([i*spacing,0])[0]<w;i++) lines += `M${to([i*spacing,0])[0]} 0v${h}`;
  for (let i=b;to([0,i*spacing])[1]<h;i--) lines += `M0 ${to([0,i*spacing])[1]}h${w}`;
  return html`<path class="grid" d="${lines}"/>`;
}
function plan(f,small=false) {
  if (!f.plan) return html`<p class="sub">${f.type==="Stopped" ? "No results kept for this rule." : "No accepted drawing for this row."}</p>`;
  const {extent,things} = f.plan;
  const [w,h,pad] = small ? [170,88,13] : [420,286,46];
  const view = fit(extent,w,h,pad), to = project(view,w,h);
  const context = small ? [] : [...byId.values()].filter(t=>!things.includes(t) && t.points.some(p=>{
    const [x,y]=to(p);
    return x>=12 && y>=18 && x<=w-12 && y<=h-28;
  }));
  return html`<svg viewBox="0 0 ${w} ${h}" class="plan" role="img" aria-label="Plan of ${full(f)}. ${summary(f)}">
    ${small ? "" : grid(view,w,h)}
    ${context.map(t=>shape(t,to,"context"))}
    ${things.map(t=>shape(t,to,"subject"))}
    ${measure(f,to,view.k,small)}
    ${small ? "" : [labels(f,to,w,h),scaleBar(view.k,w,h)]}
  </svg>`;
}
