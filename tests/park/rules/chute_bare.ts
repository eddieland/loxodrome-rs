/** Count metre marks with no post within a metre, starting at zero. */
import { atMost, draw, example, fails, meters, mm, nearIfCovered, rule } from "loxodrome/rules";
import { Chute, Post, placeAlong } from "../kinds.ts";

const chute = (length: number) => draw(Chute, "C", [[0, 0], [length, 0]]);

export default rule({
  id: "chute.bare",
  version: 1,
  each: Chute,
  limit: atMost("max_bare"),
  reach: meters(1),

  judge(chute) {
    let bare = 0;
    let distance = meters(0);
    // Allow one map grid step for the last mark.
    const end = chute.length().plus(mm(0.1));
    while (distance <= end) {
      const mark = placeAlong(chute, distance) ?? chute.end();
      const posts = nearIfCovered(Post, mark, meters(1));
      if (posts === null) return { value: bare, soFar: true };
      if (posts.length === 0) bare++;
      distance = distance.plus(meters(1));
    }
    return bare;
  },

  examples: [
    example("One post covers two of seven marks", [chute(6), draw(Post, "P", [[0.5, 0]])]),
    example("A millimetre short of the sixth mark", [chute(4.999)]),
    example("Six bare marks", [chute(5)], fails("C", 6, [0, 0])),
    example("Both ends count", [chute(20)], fails("C", 21, [0, 0])),
  ],
});
