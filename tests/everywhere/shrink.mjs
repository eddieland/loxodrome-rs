// Keep the failing comparison and field. A rejection, timeout or unrelated
// trap is never an improvement, however small the file.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { build, folder, interpret, json } from "./build.mjs";
import { compare } from "./compare.mjs";
import { simpler } from "./generate.mjs";

function* smaller(park) {
  for (const [kind, rows] of Object.entries(park)) {
    if (!Array.isArray(rows)) continue;
    for (const [i, row] of rows.entries()) {
      yield { ...park, [kind]: rows.toSpliced(i, 1) };
      const replace = one => ({ ...park, [kind]: rows.with(i, one) });
      for (const key of Object.keys(row)) {
        if (key === "id" || key === "geometry") continue;
        if (key === "posts" && row.posts.length > 1) {
          for (let j = 0; j < row.posts.length; j++) yield replace({ ...row, posts: row.posts.toSpliced(j, 1) });
        }
        const one = { ...row };
        delete one[key];
        yield replace(one);
      }
    }
  }
}

export async function shrink(file) {
  let { r, park } = json(file);
  let attempt = 0;
  const compile = rule => build([{ r: rule, maps: [park] }], { suffix: "_try" + attempt++ });
  let built = await compile(r);
  const [failure] = await compare(built);
  assert.equal(failure.status, "different", "No reproducible difference");
  const matches = result => result.status === failure.status && result.stage === failure.stage && result.field === failure.field;
  const path = `${folder}/small-${r.seed}.json`;
  for (;;) {
    writeFileSync(path, JSON.stringify({ r, park }, null, 2) + "\n");
    // A single browser and a single Wasmtime compilation for all row deletions.
    const candidates = Array.from(smaller(park));
    if (candidates.length) {
      const [c] = built.cases;
      c.maps = candidates;
      await interpret([c]);
      const index = (await compare(built)).findIndex(matches);
      if (index >= 0) {
        park = candidates[index];
        continue;
      }
    }
    let changed = false;
    for (const candidate of simpler(r)) {
      const next = await compile(candidate);
      const [result] = await compare(next);
      if (matches(result)) {
        built = next;
        r = candidate;
        changed = true;
        break;
      }
    }
    if (!changed) break;
  }
  console.log("Replay with node tests/everywhere/run.mjs --replay", path);
}
