/** No side of a pit is too long, from one corner to the next. */
import { Length, atMost, draw, example, fails, mm, rule } from "loxodrome/rules";
import { Pit } from "../kinds.ts";

export default rule({
  id: "pit.sides",
  version: 1,
  each: Pit,
  limit: atMost("max_side_mm", Length),

  judge(pit) {
    const corners = pit.places();
    let before = corners.at(-1)!; // The last corner is joined to the first.
    let [value, at] = [mm(0), before];
    for (const corner of corners) {
      const side = before.distanceTo(corner);
      if (side > value) [value, at] = [side, before];
      before = corner;
    }
    return { value, at };
  },

  examples: [
    example("3 m, back to the first corner", [draw(Pit, "P", [[0, 0], [2, 0], [2, 3], [0, 3]])]),
    example(
      "1 mm more, only from the last corner to the first",
      [draw(Pit, "P", [[0, 0], [2, 1], [0, 3.001]])],
      fails("P", mm(3001), [0, 3.001]),
    ),
    example("1 mm more on the way", [draw(Pit, "P", [[0, 0], [3.001, 0], [1, 2]])], fails("P", mm(3001), [0, 0])),
  ],
});
