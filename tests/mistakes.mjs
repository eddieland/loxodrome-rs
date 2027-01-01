// Each mistake in `tests/mistakes/` is found on its line, and nothing else. `node tests/mistakes.mjs`, from the folder above.

import "./root.mjs";
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

const wrong = [];
for (const name of ["types", "objects"]) {
  const file = `tests/mistakes/${name}.ts`;
  // One at a time: `lint.mjs` runs only over what has the right types.
  const config = `target/${name}.json`;
  writeFileSync(config, JSON.stringify({ extends: "../tests/mistakes/tsconfig.json", include: ["../typescript/core.d.ts", `../${file}`] }));
  const { stdout, stderr } = spawnSync("node", ["typescript/check.mjs", config], { encoding: "utf8" });
  const found = new Set([...stdout.matchAll(/^(\S+?):(\d+):/gm)].map(([, at, line]) => `${at}:${line}`));
  const lines = readFileSync(file, "utf8").split("\n");
  const wanted = lines.flatMap((line, at) => (line.endsWith("// wrong") ? [`${file}:${at + 1}`] : []));
  if (!wanted.length || wanted.some((one) => !found.delete(one)) || found.size) wrong.push(`${name}:\n${stdout}${stderr}`);
}
console.log(wrong.length ? wrong.join("\n") : "each mistake in TypeScript is found");
process.exitCode = wrong.length ? 1 : 0;
