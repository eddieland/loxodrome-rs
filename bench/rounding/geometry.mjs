// Exercise the page's actual Wasm on the same maps as the Python native extension.
import { readFileSync, writeFileSync } from "node:fs";
import { loadCore } from "../../page/core.mjs";
import { ask, openMap } from "../../page/rules.mjs";
import assert from "node:assert/strict";

const c = await loadCore(readFileSync("page/engine.wasm"));
const { schema, declaration, kinds, depth, cases } = JSON.parse(readFileSync("target/probes.json"));
function listing(item) {
  const list = c.list_new();
  c.list_add(list, item);
  return list;
}
function middle(profile) {
  return c.reading_length(c.along_read(profile, 2, c.along_stat(profile, 4, 0) / 2), 0);
}
for (const [rows, radius, expected] of cases) {
  const map = openMap(c, schema, JSON.stringify(rows));
  const rule = ask(c, "open_rule", JSON.stringify([schema, declaration, "", ""]));
  const [left, right] = ask(c, "things", "", kinds.Chute);
  const [pit] = ask(c, "things", "", kinds.Pit);
  assert.equal(c.judge_begin(rule, left), 1);
  assert.equal(c.judge_at(rule, left, 0), -1);
  const start = c.place_on(left, 0), end = c.place_on(left, 1);
  const width = c.along_open(0, listing(left), listing(right));
  const height = c.along_open(2, listing(left), 0);
  const count = c.list_count(c.near_place(start, listing(kinds.Post), radius));
  const actual = [c.place_distance(start, end), middle(height), middle(width), c.area_size(pit),
    c.direction_deg(start, end), c.along_stat(width, 2, radius/2), count,
    c.number_of(pit, depth), c.line_length(left)];
  assert.deepEqual(actual, expected);
  c.drop_rule(rule);
  c.drop_map(map);
}
writeFileSync("bench/rounding/geometry-hosts.txt", cases.length + " × 9 native Python and page Wasm values agree exactly.\n");
