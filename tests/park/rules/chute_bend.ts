/** How sharply does the chute turn at its sharpest corner? */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Angle, Chute, turns } from "../kinds.ts";

export default rule({
  id: "chute.bend",
  version: 1,
  each: Chute,
  limit: atMost("max_bend_deg", Angle),

  judge(chute) {
    let value = new Angle(0, "deg");
    let at = chute.start();
    for (const [corner, turn] of turns(chute)) {
      if (turn.abs() > value) [value, at] = [turn.abs(), corner];
    }
    return { value, at };
  },

  examples: [
    example("One piece", [draw(Chute, "C", [[0, 0], [10, 0]])]),
    example("Just under", [draw(Chute, "C", [[0, 0], [10, 0], [10.05, 10]])]),
    example(
      "Just over to the left",
      [draw(Chute, "C", [[0, 0], [10, 0], [10, 0], [9.95, 10]])],
      fails("C", new Angle(90.286, "deg"), [10, 0]).within(new Angle(5, "mdeg")),
    ),
    example(
      "Back at the second corner",
      [draw(Chute, "C", [[0, 0], [10, 0], [14, -3], [10, 0]])],
      fails("C", new Angle(180, "deg"), [14, -3]),
    ),
  ],
});
