// What rules say that call the measurements of the park, worked out by hand.

import { same } from "./same.mjs";

export const MEASURES = "tests/park/measures/park-measures.wasm";
export const CHUTES = "tests/park/chutes.json";
export const STRIP = "tests/park/strip.json";
/** Languages that can call one. */
export const LANGUAGES = ["py", "rs", "ts"];

/** The far join cuts the right side at 10/11 m, rounded on the map. */
export function cutsRightSide({ findings, gaps }) {
  return !gaps.length && same(findings.map(f => [f.key, f.measured, f.at]), [
    ["post.strip/P", 1, { lon_ndeg: 8983, lat_ndeg: 8221 }],
  ]);
}

/** Whether this is the report of `chute.drops` on the small map. The reasons come out as if it had looked itself. */
export function isRight({ findings, gaps }) {
  const found = findings.map((one) => [one.subjects, one.measured, one.at.lon_ndeg]);
  const missing = gaps.map((one) => [one.subjects[0], one.reason, one.about]);
  return same([found, missing], [[[["A"], 1900, 20000]], [["C", "missing_height", "C"], ["D", "missing_value", "unseen"]]]);
}

/** On this map the rule `slide.total` asks for something that makes the measurement stop. */
export const STOPS = { crs: "OGC:CRS84",
  slide: [{ id: "S", geometry: [[0, 0], [100, 0]], posts: ["P", "P", "P", "P"] }],
  post: [{ id: "P", geometry: [0, 0], age_group: "all" }],
};
export const WHY = /slide\.total: it stopped at S: measures\/lib\.rs, line \d+: -1 is less than none/;
