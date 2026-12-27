// Install the actual tarball in an empty project. No workspace imports in the consumer.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { compiled, python } from "./same.mjs";

const read = (file) => readFileSync(file, "utf8");
const cwd = mkdtempSync(resolve(tmpdir(), "loxodrome-"));
const packed = JSON.parse(execFileSync("npm", ["pack", "./page", "--ignore-scripts", "--json", "--pack-destination", "target"]));
const [{ filename, files }] = packed;
assert.deepEqual(files.map(({ path }) => path).sort(), [
  "COPYRIGHT-library.html", "LICENSE", "README.md", "THIRD_PARTY.txt", "core.mjs", "engine.wasm", "index.d.mts", "index.mjs", "package.json", "rules.mjs",
].sort());
writeFileSync(resolve(cwd, "package.json"), '{"private":true,"type":"module"}');
execFileSync("npm", ["install", "--offline", "--ignore-scripts", "--no-audit", "--no-fund", resolve("target", filename)], { cwd });
const pkg = JSON.parse(read(resolve(cwd, "node_modules/loxodrome/package.json")));
assert.equal(pkg.private, true);
assert.ok(!pkg.scripts && !pkg.dependencies);
const consumer = resolve(cwd, "consumer.mjs");
writeFileSync(consumer, 'export { judge } from "loxodrome";');
writeFileSync(resolve(cwd, "consumer.mts"), `
import { judge, type Covers, type Report } from "loxodrome";
const covers: Covers = {
  shell: [[0,0],[10000,0],[0,10000]], kinds: {slide: "world"}, incoming_m: {"frame.posts": 3}
};
const report: Report = await judge("{}", JSON.stringify({ covers }), [new Uint8Array()], { profile: "" });
const missing: string[] | undefined = report.missing_tables?.swing;
const build: { version: number, module: string, source?: string } = report.builds["swing.room"];
const value: number | undefined = report.findings[0]?.limit.value;
for (const answer of [...report.findings, ...report.gaps]) {
  const key: string = answer.key;
  const subjects: string[] = answer.subjects;
}
const bound: "lower" | "upper" | undefined = report.findings[0]?.bound;
const equality: boolean | undefined = report.findings[0]?.limit.break_at;
const high: number | undefined = report.findings[0]?.limit.upper?.value;
const where: string | null | undefined = report.findings[0]?.limit.upper?.where.corner;
const certain: boolean | undefined = report.findings[0]?.limit.certain;
const others: string[] | undefined = report.findings[0]?.limit.alternatives;
// @ts-expect-error A gap names its subjects together.
report.gaps[0]?.subject;
// @ts-expect-error The caller supplies module bytes.
await judge("{}", "{}", ["a path"]);
`);
execFileSync(resolve("node_modules/.bin/tsc"), ["--strict", "--noEmit", "--target", "es2023", "--module", "nodenext", "consumer.mts"], { cwd, stdio: "inherit" });
const { judge } = await import(pathToFileURL(consumer));
const map = "example/data/playground.json";
const profile = "example/data/busy.toml";
const layout = read("page/schema.json");
const rows = read(map);
for (const end of ["py", "rs", "ts"]) {
  const module = readFileSync(`page/swing_room.${end}.wasm`);
  assert.deepEqual(await judge(layout, rows, [module]), compiled(python(map), module));
  const absent = await judge(layout, '{"crs":"OGC:CRS84"}', [module]);
  assert.deepEqual(absent.missing_tables, { swing: ["swing.room"] });
  delete absent.missing_tables;
  assert.deepEqual(await judge(layout, '{"crs":"OGC:CRS84","swing":[]}', [module]), absent);
  assert.deepEqual(await judge(layout, rows, [module], { profile: read(profile) }), compiled(python(map, profile), module));
  const duplicate = await judge(layout, rows, [module, module]);
  assert.match(duplicate.stopped[0].why, /another rule/);
  const refused = await judge(layout, rows, [new Uint8Array(), module]);
  assert.equal(refused.stopped.length, 1);
  assert.deepEqual(refused.findings, python(map).findings);
}
// A contract mismatch must not silently drop a rule. Keep section lengths unchanged.
for (const [fieldName, version, diagnosis] of [
  ['"format":3', 1, /rebuild for format 3/],
  ['"words_of_core":3', 0, /rebuild for revision 3/],
  ['"words_of_core":3', 2, /rebuild for revision 3/],
  ['"format":3', 2, /rebuild for format 3/],
  ['"words_of_core":3', 4, /rebuild for revision 3/],
]) {
  const bytes = readFileSync("page/swing_room.py.wasm");
  const field = Buffer.from(fieldName);
  const start = bytes.indexOf(field);
  assert.ok(start >= 0);
  bytes[start + field.length - 1] = 48 + version;
  const refused = await judge(layout, rows, [bytes]);
  assert.equal(refused.findings.length, 0);
  assert.match(refused.stopped[0].why, diagnosis);
}
console.log(`${filename} matches Python with and without a profile`);
