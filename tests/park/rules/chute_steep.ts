/**
 * No stretch of a chute falls or climbs too much for its length, seen from above.
 *
 * A stretch is from one drawn position to the next. A finding points at the start of the steepest one, and shows its
 * end. A fall on the spot counts for one of 1 mm.
 */
import { atMost, draw, example, fails, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

/** With a position each 2 m. */
const chute = (...heights: number[]) =>
  draw(Chute, "C", heights.map((_, at) => [2 * at, 0] as const), {}, heights.map(meters));

export default rule({
  id: "chute.steep",
  version: 1,
  each: Chute,
  limit: atMost("max_fall_mm_for_each_m"),
  shows: ["to"],

  judge(chute) {
    const places = chute.places();
    let [worst, at, to] = [-1, chute.start(), chute.end()];
    for (const [index, next] of places.slice(1).entries()) {
      const one = places[index]!;
      const fall = next.height().minus(one.height()).abs();
      const steep = Math.round(fall.partOf(one.distanceTo(next).max(mm(1))) * 1000);
      if (steep > worst) [worst, at, to] = [steep, one, next];
    }
    return { value: worst, at, show: { to } };
  },

  examples: [
    example("1.4 m on 2 m", [chute(1.4, 0)]),
    example(
      "Same slope over 2 m and 200 mm",
      [chute(1.402, 0), draw(Chute, "short", [[0, 0], [0.2, 0]], {}, [mm(140.2), mm(0)])],
      fails("C", 701, [0, 0], { to: [2, 0] }),
      fails("short", 701, [0, 0], { to: [0.2, 0] }),
    ),
    example("Only its middle is steep", [chute(3, 2, 0, 0)], fails("C", 1000, [2, 0], { to: [4, 0] })),
    example("Up is as steep as down", [chute(0, 2)], fails("C", 1000, [0, 0], { to: [2, 0] })),
    example("Nobody measured its heights", [draw(Chute, "C", [[0, 0], [2, 0]])], noVerdict("C", "missing_height")),
  ],
});
