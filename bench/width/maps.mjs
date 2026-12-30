// Use the park's actual paired drawings, or a straight row of separate walks.
import { draw } from "../maps.mjs";
import { createWriteStream, mkdirSync, writeFileSync } from "node:fs";
import { once } from "node:events";

const folder = "target/width";
mkdirSync(folder, { recursive: true });
const { rows } = draw(42, 1024);
writeFileSync(`${folder}/original.json`, JSON.stringify(rows));
for (const [name, count, edges] of [["row", 400, 64], ["park", rows.slide.length, 0], ["large", 100000, 16], ["solo", 400, 64]]) {
  for (const cheap of [false, true]) {
    const file = createWriteStream(`${folder}/${name}${cheap ? "-cheap" : ""}.json`);
    file.write('{"crs":"OGC:CRS84","bank":[');
    for (let i = 0; i < count; i++) {
      for (const right of [false, true]) {
        let geometry = edges ? Array.from({ length: edges + 1 }, (_, j) =>
          [6000 * j, i * 50000 + (right ? 12000 + (i % 7) * 1500 + 400 * (j % 3) : 0)])
          : (right ? rows.net : rows.slide)[i].geometry;
        if (cheap) geometry = [geometry[0], geometry.at(-1)];
        const id = (right ? "r" : "l") + i;
        if (!file.write((i || right ? "," : "") + JSON.stringify({id, geometry}))) await once(file, "drain");
      }
    }
    file.write('],"walk":[');
    for (let i = 0; i < count; i++) {
      const beside = name === "solo" ? [] : [i - 2, i - 1, i + 1, i + 2].filter(j => j >= 0 && j < count).map(String);
      const row = { id: String(i), left: ["l" + i], right: ["r" + i], beside };
      if (!file.write((i ? "," : "") + JSON.stringify(row))) await once(file, "drain");
    }
    file.end("]}");
    await once(file, "finish");
  }
}
