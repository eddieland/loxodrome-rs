/** Limit the fall over exactly five meters. */
import { Length, atMost, draw, example, fails, heights, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

export default rule({
  id: "chute.over",
  version: 1,
  each: Chute,
  limit: atMost("max_fall_mm", Length),
  shows: ["to"],
  judge(chute) {
    // A fall is negative, so the greatest fall is the least change.
    const fall = heights(chute).changeOver(meters(5)).min();
    return { value: mm(0).minus(fall.value).max(mm(0)), at: fall.at, show: { to: fall.beside } };
  },

  examples: [
    example("First window ending at the foot",
      [draw(Chute, "C", [[0, 0], [3, 0], [7, 0], [10, 0]], {}, [mm(800), mm(800), mm(0), mm(0)])],
      fails("C", mm(800), [2, 0], { to: [7, 0] })),
    example("Uphill", [draw(Chute, "C", [[0, 0], [6, 0]], {}, [mm(0), mm(800)])]),
    example("Short", [draw(Chute, "C", [[0, 0], [4, 0]])], noVerdict("C", "too_short")),
    example("Missing height", [draw(Chute, "C", [[0, 0], [6, 0]])], noVerdict("C", "missing_height")),
  ],
});
