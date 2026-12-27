/** Count where a chute meets itself and mark the first place. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Chute, ownCrossings } from "../kinds.ts";

export default rule({
  id: "chute.turns",
  version: 1,
  each: Chute,
  limit: atMost("max_crossings"),

  judge(chute) {
    const places = ownCrossings(chute);
    const at = places[0];
    if (at === undefined) return 0;
    return { value: places.length, at };
  },

  examples: [
    example("Straight back", [draw(Chute, "C", [[1, 0], [1, 10], [1, 8]])], fails("C", 1, [1, 10])),
    example("A narrow hairpin", [draw(Chute, "C", [[1, 0], [1, 10], [1.001, 8]])]),
  ],
});
