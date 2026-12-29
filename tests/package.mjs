// Install the actual tarball in an empty project. No workspace imports in the consumer.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { compiled, python } from "./same.mjs";

const read = (file) => readFileSync(file, "utf8");
const name = "@eddieland/loxodrome";
const manifest = JSON.parse(read("page/package.json"));
const pythonPin = `loxodrome==${manifest.version}`;
assert.equal(JSON.parse(read("package.json")).private, true);
const rc = process.argv[2] === "--rc";
const tag = rc ? "next" : "latest";
const destination = rc ? "target/npm-rc" : "target";
const work = mkdtempSync(resolve(tmpdir(), "loxodrome-"));
process.on("exit", () => rmSync(work, { recursive: true, force: true }));
let source = "./page";
if (rc) {
  // Only the first tag rehearsal needs a second package. Keep the checkout at the release version.
  assert.equal(manifest.version, "0.1.0");
  source = resolve(work, "page");
  cpSync("page", source, { recursive: true });
  manifest.version = "0.1.0-rc.1";
  writeFileSync(resolve(source, "package.json"), JSON.stringify(manifest, null, 2) + "\n");
  writeFileSync(resolve(source, "README.md"), read("page/README.md").replace(`${name}@0.1.0`, `${name}@${manifest.version}`));
  mkdirSync(destination, { recursive: true });
}
const { version } = manifest;
const [{ filename, integrity }] = JSON.parse(execFileSync("npm", ["pack", source, "--ignore-scripts", "--json", "--pack-destination", destination]));
assert.equal(filename, `eddieland-loxodrome-${version}.tgz`);
const tarball = resolve(destination, filename);
const cwd = resolve(work, "project");
mkdirSync(cwd);
// Give the dry run an empty cache so it cannot see an earlier publication of this version.
const dry = spawnSync("npm", [
  "publish", tarball, "--dry-run", "--offline", "--ignore-scripts", "--tag", tag,
  "--cache", resolve(work, ".npm"), "--json", "--loglevel=notice",
], { cwd, encoding: "utf8" });
assert.equal(dry.status, 0, dry.stderr);
assert.ok(dry.stderr.includes(`with tag ${tag} and public access (dry-run)`), dry.stderr);
const result = JSON.parse(dry.stdout);
const published = result[name] ?? result;
assert.equal(published.name, name);
assert.equal(published.version, version);
assert.equal(published.integrity, integrity);
const files = published.files.map(({ path }) => path).sort();
assert.deepEqual(files, [
  "COPYRIGHT-library.html", "LICENSE", "README.md", "THIRD_PARTY.txt", "core.mjs", "engine.wasm", "index.d.mts", "index.mjs", "package.json", "rules.mjs",
].sort());
console.log(`Dry run: ${name}@${version}, ${tag}, public access, ${integrity}\n${files.join("\n")}`);
writeFileSync(resolve(cwd, "package.json"), '{"private":true,"type":"module"}');
execFileSync("npm", ["install", "--offline", "--ignore-scripts", "--no-audit", "--no-fund", tarball], { cwd });
const installed = resolve(cwd, "node_modules", name);
const pkg = JSON.parse(read(resolve(installed, "package.json")));
assert.equal(pkg.name, name);
assert.equal(pkg.version, version);
assert.ok(!Object.hasOwn(pkg, "private"));
assert.deepEqual(pkg.publishConfig, { access: "public" });
assert.ok(!pkg.scripts && !pkg.dependencies);

const readme = read(resolve(installed, "README.md"));
assert.ok(readme.includes(`\`npm install --save-exact ${name}@${version}\``));
assert.ok(readme.includes(`\`uv add ${pythonPin}\``));

// A wheel built from this commit stands in for the published PyPI wheel, even for the npm RC.
// Install only the locked dependencies first. The new wheel is the sole source of loxodrome.
const env = { ...process.env, UV_OFFLINE: "1", UV_PROJECT_ENVIRONMENT: resolve(cwd, ".venv") };
for (const key of ["VIRTUAL_ENV", "PYTHONPATH", "UV_PYTHON"]) delete env[key];
const interpreter = resolve(".venv/bin/python");
execFileSync("uv", ["build", "--wheel", "--python", interpreter, "--out-dir", work, "loxodrome"], { env });
execFileSync("uv", [
  "sync", "--locked", "--no-dev", "--package", "loxodrome", "--no-install-workspace", "--python", interpreter,
], { env });
execFileSync("uv", ["pip", "install", "--no-index", "--no-build", "--find-links", work, pythonPin], { cwd, env });

// Compile the four files from the installed wheel's README and run the installed Node example verbatim.
const pythonReadme = execFileSync("uv", [
  "run", "python", "-I", "-c", 'from importlib.metadata import metadata; print(metadata("loxodrome")["Description"])',
], { cwd, env, encoding: "utf8" });
for (const directory of ["rules", "data"]) mkdirSync(resolve(cwd, directory));
for (const file of ["schema.toml", "rules/tree_load.py", "rules/tree_load.toml", "data/rows.json"]) {
  const block = pythonReadme.split("`" + file + "`\n\n```")[1].split("```")[0];
  writeFileSync(resolve(cwd, file), block.slice(block.indexOf("\n") + 1));
}
execFileSync("uv", ["run", "lox", "compile", "rules/tree_load.py"], { cwd, env });
writeFileSync(resolve(cwd, "judge.mjs"), readme.split("```js\n")[1].split("```")[0]);
const tree = JSON.parse(execFileSync(process.execPath, ["judge.mjs"], { cwd }));
assert.deepEqual(tree.stopped, []);
assert.deepEqual(tree.tried.stopped, []);
assert.deepEqual(tree.tried.findings.map(f => [f.key, f.measured]), [["tree.load/B", 4]]);
assert.deepEqual(tree.tried.gaps.map(g => [g.key, g.reason]), [["tree.load/C", "missing_value"]]);
console.log("Node README: B has four apples, C has no count");

const consumer = resolve(cwd, "consumer.mjs");
writeFileSync(consumer, 'export { judge } from "@eddieland/loxodrome";');
writeFileSync(resolve(cwd, "consumer.mts"), `
import { judge, type Covers, type Report } from "@eddieland/loxodrome";
const covers: Covers = {
  shell: [[0,0],[10000,0],[0,10000]], kinds: {slide: "world"}, incoming_m: {"frame.posts": 3}
};
const report: Report = await judge("{}", JSON.stringify({ covers }), [new Uint8Array()], { profile: "" });
const missing: string[] | undefined = report.missing_tables?.swing;
const build: { version: number, module: string, source?: string } = report.builds["swing.room"];
const value: number | undefined = report.findings[0]?.limit.value;
const vertex: number | undefined = report.findings[0]?.constructed?.[0]?.lon_ndeg;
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
