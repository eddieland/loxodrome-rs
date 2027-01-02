/** Limit the largest rise of at least 100 mm over at most five meters. */
import { Length, atMost, draw, example, fails, heights, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

const levels = [200, 0, 0, 80, 60, 200, 200, 100];

export default rule({
  id: "chute.rises",
  version: 1,
  each: Chute,
  limit: atMost("max_rise_mm", Length),
  shows: ["to"],

  judge(chute) {
    let most = mm(0);
    let start = chute.start(), end = chute.end();
    for (const rise of heights(chute).swings(mm(100))) {
      if (rise.change > most && rise.length <= meters(5)) {
        most = rise.change;
        start = rise.start.at;
        end = rise.end.at;
      }
    }
    if (most <= mm(0)) return null;
    return { value: most, at: start, show: { to: end } };
  },

  examples: [
    example("Leave the low late and reach the high early",
      [draw(Chute, "C", levels.map((_, i) => [i, 0] as const), {}, levels.map(mm))],
      fails("C", mm(200), [2, 0], { to: [5, 0] })),
    example("Long climb", [draw(Chute, "C", [[0, 0], [6, 0]], {}, [mm(0), mm(500)])]),
    example("Missing height", [draw(Chute, "C", [[0, 0], [2, 0]])], noVerdict("C", "missing_height")),
  ],
});
