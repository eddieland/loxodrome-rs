/** Use the separate peak survey until the walk is drawn. */
import { Length, atMost, draw, example, fails, heights, isDrawn, mm, noVerdict, rule } from "loxodrome/rules";
import { Walk } from "../kinds.ts";

export default rule({
  id: "walk.peak",
  version: 1,
  each: Walk,
  limit: atMost("max_peak_mm", Length),
  judge(walk) {
    if (!isDrawn(walk)) return walk.recordedPeak;
    const peak = heights(walk).max();
    return { value: peak.value, at: peak.at };
  },
  examples: [
    example("Separate survey", [draw(Walk, "W", [], { recordedPeak: mm(900) })]),
    example("Missing pin", [draw(Walk, "W", [], { recordedPeak: mm(901) })], noVerdict("W", "missing_value")),
    example("High end", [draw(Walk, "W", [[0, 0], [2, 0]], {}, [mm(0), mm(901)])], fails("W", mm(901), [2, 0])),
    example("Plan only", [draw(Walk, "W", [[0, 0], [2, 0]])], noVerdict("W", "missing_height")),
  ],
});
