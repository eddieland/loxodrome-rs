/** Keep benches off lawns. */
import { atMost, draw, example, fails, meters, near, noVerdict, noVerdictOn, rule } from "loxodrome/rules";
import { Bench, Lawn } from "../kinds.ts";

const lawn = draw(Lawn, "L", [[-1, -1], [1, -1], [0, 1]]);
export default rule({
  id: "bench.lawn",
  version: 1,
  each: Bench,
  limit: atMost("max_lawns"),
  reach: meters(1),
  judge(bench) {
    if (!bench.knows("geometry")) throw noVerdictOn("missing_value", bench);
    if (bench.geometry === null) return null;
    const spot = bench.place();
    let count = 0;
    for (const lawn of near(Lawn, spot, meters(1))) {
      if (lawn.holds(spot)) count++;
    }
    return { value: count, at: spot };
  },
  examples: [
    example("Outside", [draw(Bench, "B", [[2, 0]]), lawn]),
    example("Inside", [draw(Bench, "B", [[0, 0]]), lawn], fails("B", 1, [0, 0])),
    example("No survey", [draw(Bench, "B", [])], noVerdict("B", "missing_value")),
    example("No location", [draw(Bench, "B", [], { geometry: null })]),
  ],
});
