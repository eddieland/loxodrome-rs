// Run with node docs/geometry/rows.mjs to see every row and the byte counts.
// XY in nanodegrees. The ramp has ellipsoidal heights in millimeters.
const corner = [12000, 8000];
const ramp = [[10000, 0, 1250], [48000, 9000, 500], [50000, 18000, 0]];
const lawn = [[0, 0], [80000, 0], [80000, 60000], [0, 60000]];
const pond = [[20000, 10000], [20000, 40000], [50000, 40000], [50000, 10000]];
const walk = [[[0, 0], [0, 10000]], [[0, 40000], [0, 60000]]];
const things = [
  ["post", "Point", corner],
  ["ramp", "LineString", ramp],
  ["lawn", "Polygon", [lawn]],
  ["bed", "Polygon", [lawn, pond]],
  ["walk", "MultiLineString", walk],
];
function map(point, item) {
  return typeof item[0] === "number" ? point(item) : item.map(p => map(point, p));
}
const degrees = ([x,y,z]) => z === undefined ? [x/1e9,y/1e9] : [x/1e9,y/1e9,z/1000];
const names = ([lon_ndeg,lat_ndeg,z]) => ({lon_ndeg,lat_ndeg,z});
function forms(id, type, data) {
  const polygon = type === "Polygon";
  const lists = polygon ? data.map(ring => [...ring,ring[0]]) : data;
  const geometry = polygon ? {shell:data[0],holes:data.slice(1)} : data;
  const named = polygon ? {shell:map(names,data[0]),holes:map(names,data.slice(1))} : map(names,data);
  const flat = type === "Point" ? [data] : (type === "LineString" || (polygon && data.length === 1)) ? lists : null;
  const line = polygon && flat ? data[0] : flat;
  return {
    old: line && {id,at:line.map(([x,y]) => [y,x]),heights_mm:id === "ramp" ? ramp.map(p => p[2]) : undefined},
    geojson: {id,geometry:{type,coordinates:map(degrees,lists)}},
    grid: {id,geometry},
    named: {id,geometry:named},
  };
}
const sizes = {};
for (const thing of things) {
  const row = sizes[thing[0]] = {};
  for (const [key,value] of Object.entries(forms(...thing))) {
    const text = JSON.stringify(value);
    console.log(thing[0],key,value ? text : "cannot express");
    row[key] = value ? Buffer.byteLength(text) : null;
  }
}
console.table(sizes);
