/** Leave room between strips of edging. */
import { Length, atLeast, draw, emit, example, fails, meters, mm, near, nearestGap, noVerdict, rule } from "loxodrome/rules";
import { Edging } from "../kinds.ts";

const a = draw(Edging, "A", [[0, 0], [10, 0]]);
const b = (y: number, z: number) => draw(Edging, "B", [[0, y], [10, z]]);

export default rule({
  id: "edging.close",
  version: 1,
  each: Edging,
  limit: atLeast("min_apart_mm", Length),
  reach: meters(5),
  horizon: meters(5),
  judge(edging) {
    for (const other of near(Edging, edging, meters(5))) {
      if (edging.precedes(other)) {
        const gap = nearestGap(edging, other).min();
        emit(other, { value: gap.value, at: gap.at });
      }
    }
    return null;
  },
  examples: [
    example("Parallel", [a, b(3, 3)]),
    example("Just enough", [a, b(2, 2)]),
    example("One millimetre short", [a, b(1.999, 3)], fails("A@B", mm(1999), [0, 0])),
    example("Close at the start", [a, b(1, 4)], fails("A@B", mm(1000), [0, 0])),
    example("Nothing located nearby", [a, draw(Edging, "C", [])], noVerdict("A", "missing_value"), noVerdict("C", "missing_value")),
  ],
});
