/** Count other surveyed benches within a metre. */
import { atMost, draw, example, fails, isDrawn, meters, nearDrawn, rule } from "loxodrome/rules";
import { Bench } from "../kinds.ts";

const a = draw(Bench, "A", [[0, 0]]);
const b = draw(Bench, "B", [[0.5, 0]]);
const c = draw(Bench, "C", []);
export default rule({
  id: "bench.drawn",
  version: 1,
  each: Bench,
  limit: atMost("max_nearby"),
  reach: meters(1),
  judge(bench) {
    if (!isDrawn(bench)) return null;
    return nearDrawn(Bench, bench, meters(1)).length;
  },
  examples: [
    example("One surveyed", [a, c]),
    example("Two close", [a, b, c], fails("A", 1, [0, 0]), fails("B", 1, [0.5, 0])),
  ],
});
