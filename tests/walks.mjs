// The same full findings, including both paths, in the native and page hosts.
import assert from "node:assert/strict";

export const walks = "tests/park/walks.json";
export function checkWalks({ findings, gaps, stopped }) {
  assert.deepEqual(stopped, []);
  const point = (lon_ndeg, lat_ndeg) => ({lon_ndeg, lat_ndeg});
  const a = point(89832, 27132), b = point(0, 27132), c = point(89832, 0), d = point(0, 0);
  assert.deepEqual(findings.map(f => [f.key, f.subjects, f.measured, f.at, f.constructed]), [
    ["walk.middle/S", ["S"], 2000, point(8983, 13566), [point(8983, 27132), point(8983, 0)]],
    ["walk.outline/W", ["W"], 1, point(44916, 13566), [a, b, c, d, a]],
  ]);
  assert.deepEqual(gaps.map(g => [g.key, g.reason, g.about]), [
    ["walk.middle/F", "too_short", "far"], ["walk.middle/P", "too_short", "polar"],
    ["walk.outline/F", "too_short", "far"], ["walk.outline/P", "too_short", "polar"],
  ]);
}
