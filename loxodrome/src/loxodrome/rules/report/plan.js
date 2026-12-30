// Project WGS84 onto the tangent plane at a real position. Longitude enters
// as a difference inside sine and cosine, including across the date line.
const ll = p=>[p.lon_ndeg,p.lat_ndeg];
const degrees = p=>p.map(x=>(x/1e9).toFixed(9)+"°").join(", ");
const all = Object.values(sets).flat();
const land = [...byId.values(),...context].filter(t=>t.points?.length);
// A shown place can be the only surveyed position in the inspection.
function firstPosition() {
  if (land.length) return land[0].points[0];
  for (const f of all) {
    const point = f.at || (f.shown && Object.values(f.shown)[0]);
    if (point) return ll(all.find(row=>row.at)?.at || point);
  }
}
const origin = firstPosition();
function plane([lon0,lat0]) {
  const rad = Math.PI/180e9, e2 = 0.0066943799901413165;
  const sin0 = Math.sin(lat0*rad), cos0 = Math.cos(lat0*rad);
  const r0 = 6378137/Math.sqrt(1-e2*sin0*sin0);
  return ([lon,lat])=>{
    const d = (lon-lon0)*rad, s = Math.sin(lat*rad), c = Math.cos(lat*rad);
    const r = 6378137/Math.sqrt(1-e2*s*s);
    const east = r*c*Math.sin(d);
    const north = (r*s-r0*sin0)*(1-e2)*cos0 - (r*c*Math.cos(d)-r0*cos0)*sin0;
    const up = sin0*s+cos0*c*Math.cos(d);
    if (up>.9999) return [east,north];
    // On a wide overview, points beyond the horizon must not fold back.
    const x=c*Math.sin(d), y=cos0*s-sin0*c*Math.cos(d), len=Math.hypot(x,y);
    const stretch=6371000*Math.atan2(len,up)/(len||1);
    return [x*stretch,y*stretch];
  };
}
const xy = origin && plane(origin);
for (const t of land) {
  t.coords=t.points;
  t.points=t.coords.map(xy);
}
// Spend work on the selected evidence and the visible pins. Thin only the
// unlabelled backdrop at crowded scales, independently of the result counts.
function backdrop(view,w,h,subjects,inset=0) {
  const dx=(w/2-inset)/view.k, dy=(h/2-inset)/view.k;
  const left=view.x-dx, right=view.x+dx, bottom=view.y-dy, top=view.y+dy;
  const visible = [];
  for (const t of land) {
    const [x,y]=t.points[0];
    if ((x<left && t.points.every(p=>p[0]<left)) || (x>right && t.points.every(p=>p[0]>right)) ||
        (y<bottom && t.points.every(p=>p[1]<bottom)) || (y>top && t.points.every(p=>p[1]>top))) continue;
    if (!subjects.includes(t)) visible.push(t);
  }
  const stride = Math.ceil(visible.length/2500);
  return stride>1 ? visible.filter((_,i)=>i%stride===0) : visible;
}
function fit(points,w,h,padding) {
  let x=Infinity,y=Infinity,u=-Infinity,v=-Infinity;
  for (const [a,b] of points) {
    x=Math.min(x,a); y=Math.min(y,b); u=Math.max(u,a); v=Math.max(v,b);
  }
  if (x===Infinity) return {x:0,y:0,k:1};
  return {x:(x+u)/2,y:(y+v)/2,k:Math.max(.000001,Math.min((w-2*padding)/Math.max(1,u-x),(h-2*padding)/Math.max(1,v-y)))};
}
function project(view,w,h) {
  return ([x,y]) => [w/2+(x-view.x)*view.k,h/2-(y-view.y)*view.k];
}
const path = (points, cls, close = false) => html`<path class="${cls}" d="M${points.join("L")}${close?"Z":""}"/>`;
const dot = ([x,y],radius,cls) => html`<circle cx="${x}" cy="${y}" r="${radius}" class="${cls}"/>`;
const text = ([x,y],label,cls="") => html`<text x="${x}" y="${y}" class="${cls}">${label}</text>`;
function shape(t,to,cls) {
  const ps = t.points.map(to);
  return html`<g class="${cls} ${t.shape}">
    ${ps.length > 1 ? path(ps,"edge",t.shape === "polygon") : ""}
    ${(ps.length>500 ? [ps[0],ps.at(-1)] : ps).map(p => dot(p,ps.length === 1 ? 4.5 : 2.6,"vertex"))}</g>`;
}
const midpoint = ([x,y],[u,v]) => [(x+u)/2,(y+v)/2];
// Keep dense context faint and cheap to pan. A single SVG path can
// contain many separate moves, with a round cap for each isolated point.
function surroundings(rows,to,cls) {
  if (rows.length<500) return rows.map(t=>shape(t,to,cls));
  const dots=[], lines=[];
  for (const t of rows) {
    const ps=t.points.map(to);
    if (ps.length===1) dots.push("M"+ps[0]+"h0");
    else lines.push("M"+ps.join("L")+(t.shape==="polygon"?"Z":""));
  }
  return html`<g class="${cls}"><path d="${lines.join("")}"/><path class="points" d="${dots.join("")}"/></g>`;
}
function scaleBar(k,w,h) {
  const step = 10**Math.floor(Math.log10(85/k));
  const size = [5,2,1].find(n => n*k*step <= 85) * step;
  const len = size*k;
  return html`<g class="scale">
    <path d="M16 ${h-22}v6h${len}v-6M${w-23} 44V24l-5 10m5 -10l5 10"/>
    ${text([26+len,h-13], Number(size.toPrecision(3))+" m","left")}
    ${text([w-23,18],"N")}</g>`;
}

function evidence(f) {
  // A named subject can have a drawing without supplying a pin for this key.
  const things = [...new Set(f.subjects.map(id=>byId.get(id)).filter(t=>t?.points))];
  const at = f.no_place || (f.reason && !f.severity && f.shown) ? null : f.at ? ll(f.at) : things[0]?.coords[0];
  const places = Object.entries(f.shown||{}).map(([s,p])=>[s,ll(p)]);
  if (at) places.unshift([f.at?"Pin":"Subject start",at]);
  if (!places.length) return null;
  if (f.constructed?.length) {
    const coords = f.constructed.map(ll);
    things.push({id:"Constructed line",shape:"constructed",coords,points:coords.map(xy)});
  }
  const ends = places.map(([,p])=>xy(p));
  return {things,places,ends,pin:at ? ends[0] : null};
}
for (const f of all) f.plan = evidence(f);
const extent = plan=>plan.ends.concat(plan.things.flatMap(t=>t.points));
const local = land.every(t=>t.points.every(p=>Math.hypot(...p)<20000)) &&
  all.every(f=>!f.plan || f.plan.ends.every(p=>Math.hypot(...p)<20000));
const offsets = p=>p.map(x=>x.toFixed(3)).join(" m E, ")+" m N";

// The small plans have no labels. Keep each witness beside the plan.
function shownWithoutPin(f) {
  if (!f.plan || f.plan.pin) return "";
  return f.plan.places.map(([name,pt])=>html`<div><code>${name} · ${degrees(pt)}</code></div>`);
}

// Shows are named places. Their separation need not be the reading.
function span(f) {
  const [p,q,...more] = f.plan.ends;
  if (!f.plan.pin || !q || more.length || !f.limit || f.bound) return false;
  const factor = get({mm:1000,cm:100,m:1,km:.001},f.unit);
  return Math.round(Math.hypot(p[0]-q[0],p[1]-q[1])*factor)===f.measured;
}
function measure(f,to,small=false) {
  const points = f.plan.ends.map(to);
  const pin = f.plan.pin && points.shift();
  return [span(f) ? path([pin,points[0]],"distance") : "",
    points.map(q=>dot(q,small?3:4,"end")),pin ? dot(pin,small?3:5,"pin") : ""];
}
// Place type after the marks, never move an endpoint to make room for it.
function labels(f,to,w,h,obstacles=[]) {
  const {ends,things,places,pin} = f.plan;
  const points = ends.map(to);
  const [p,q] = points;
  const used = [[w-23,25,14,24],[74,h-15,67,13],...obstacles];
  const reserve = ([x,y]) => used.push([x,y,7,7]);
  for (const t of things) t.points.map(to).forEach(reserve);
  (pin ? [p] : points).forEach(reserve);
  if (pin && q) {
    for (let i=1;i<=12;i++) reserve(p.map((x,j)=>x+(q[j]-x)*i/12));
  }
  function place([x,y],s,value=false) {
    if (x<0 || y<0 || x>w || y>h) return "";
    const half = s.length*(value?5.1:4.5)+3;
    const side = value && pin && q && Math.abs(p[1]-q[1])>Math.abs(p[0]-q[0]);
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
  return [span(f)?place(midpoint(p,q),reading(f),true):"",
    points.map((pt,i)=>pin && i===0 ? "" : place(pt,places[i][0],true)),
    things.map(t=>place(to(t.points[0]),t.id))];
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
  if (!f.plan) return small ? html`<span></span>` : "";
  // Fit distant groups in their own tangent plane, independently of the overview.
  if (!local) {
    const near = plane(f.plan.places[0][1]);
    const ends = f.plan.places.map(([,pt])=>near(pt));
    const things = f.plan.things.map(t=>({...t,points:t.coords.map(near)}));
    f = {...f,plan:{...f.plan,things,ends}};
  }
  const {things} = f.plan;
  const [w,h,pad] = small ? [170,88,13] : [420,286,46];
  const view = fit(extent(f.plan),w,h,pad), to = project(view,w,h);
  const around = small || !local ? [] : backdrop(view,w,h,things,14);
  return html`<svg viewBox="0 0 ${w} ${h}" class="plan" role="img" aria-label="Plan of ${full(f)}. ${summary(f)}">
    ${small ? "" : grid(view,w,h)}
    ${surroundings(around,to,"context")}
    ${things.map(t=>shape(t,to,"subject"))}
    ${measure(f,to,small)}
    ${small ? "" : [labels(f,to,w,h),scaleBar(view.k,w,h)]}
  </svg>`;
}
