// Run after npm ci and cargo build --locked -p loxodrome-schema.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";

const playground = readFileSync("example/playground/schema.toml", "utf8");

function setup(t) {
  const folder = mkdtempSync(join(tmpdir(), "park-"));
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  const file = join(folder, "kinds.ts");
  const generate = (text) => {
    writeFileSync(join(folder, "schema.toml"), text);
    return spawnSync("make", ["-s", "kinds", "schema=target/debug/lox-schema", "rule=example/playground/rules/swing_room.ts", `use=${folder}`], { encoding: "utf8" });
  };
  const first = generate(playground);
  assert.equal(first.status, 0, first.stderr);
  return { file, generate, original: readFileSync(file, "utf8") };
}

test("a bad schema leaves the previous types in the editor", (t) => {
  const { file, generate, original } = setup(t);
  const result = generate(playground.replace("choice =", "choices ="));
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /choices/);
  assert.equal(readFileSync(file, "utf8"), original);
});

test("a local edit survives even when the heading matches", (t) => {
  const { file, generate, original } = setup(t);
  writeFileSync(file, original + "// draft");
  const result = generate(playground);
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /kinds.ts.*aside/);
  assert.equal(readFileSync(file, "utf8"), original + "// draft");
});

test("refresh documentation even if the digest is unchanged, then leave the file alone", (t) => {
  const { file, generate, original } = setup(t);
  const next = playground.replace("How many seats", "How many working seats");
  assert.equal(generate(next).status, 0);
  assert.equal(readFileSync(file, "utf8"), original.replaceAll("How many seats", "How many working seats"));
  const before = statSync(file, { bigint: true }).mtimeNs;
  assert.equal(generate(next).status, 0);
  assert.equal(statSync(file, { bigint: true }).mtimeNs, before);
});

test("a changed file without a receipt needs review", (t) => {
  const { file, generate, original } = setup(t);
  rmSync(join(dirname(file), ".lox_cache"), { recursive: true });
  const next = playground.replaceAll("age_group", "age");
  const result = generate(next);
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /aside/);
  assert.equal(readFileSync(file, "utf8"), original);
  assert.equal(generate(playground).status, 0);
  assert.equal(generate(next).status, 0);
});
