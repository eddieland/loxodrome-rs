import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../../page/core.mjs";
import { openMap } from "../../page/rules.mjs";

const c = await loadCore(readFileSync("page/engine.wasm"));
openMap(c, readFileSync("target/park.json","utf8"), '{"crs":"OGC:CRS84"}');
const rows = ["lon,lat,turn,east_m,north_m,distance_um"];
for (const [lon,lat,t] of [[0,0,0],[100,45,90],[179.9999,-17,200],[-40,70,315]]) {
  const p = (x,y) => c.place_at(lat,lon,t,x,y);
  for (const [x,y] of [[2,0],[0,2]]) {
    rows.push([lon,lat,t,x,y,c.place_distance(p(0,0),p(x,y))].join(","));
  }
}
writeFileSync("bench/rounding/turn.csv", rows.join("\n") + "\n");
