/** The first walk beside this one, in id order, keeps a slow pace. */
import { atMost, draw, example, fails, inOrder, noVerdict, rule } from "loxodrome/rules";
import { Walk } from "../kinds.ts";

const pair = (b: number, c: number) => [
  draw(Walk, "A", [[0, 0], [1, 0]], { beside: ["C", "B"] }),
  draw(Walk, "C", [[0, 2], [1, 2]], { pace: c, beside: [] }),
  draw(Walk, "B", [[0, 1], [1, 1]], { pace: b, beside: [] }),
];

export default rule({
  id: "walk.first",
  version: 1,
  each: Walk,
  limit: atMost("max_paces"),

  judge(walk) {
    const side = inOrder(walk.beside);
    if (!side.length) return null;
    return side[0]!.pace;
  },

  examples: [
    example("B is first by id", pair(3, 9)),
    example("Swap the paces", pair(9, 3), fails("A", 9, [0, 0])),
    example("At the limit", pair(5, 9)),
    example("One over", pair(6, 3), fails("A", 6, [0, 0])),
    example("Unknown list", [draw(Walk, "A", [[0, 0], [1, 0]])], noVerdict("A", "missing_link")),
  ],
});
