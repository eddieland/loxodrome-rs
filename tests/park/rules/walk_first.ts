/** The first walk beside this one, in id order, keeps a slow pace. */
import { atMost, draw, example, fails, inOrder, noVerdict, rule } from "loxodrome/rules";
import { Kerb, Walk } from "../kinds.ts";

const edge = draw(Kerb, "K", [[0, 3], [1, 3]]);
const pair = (b: number, c: number) => [
  edge,
  draw(Walk, "A", [[0, 0], [1, 0]], { kerb: ["K"], beside: ["C", "B"] }),
  draw(Walk, "C", [[0, 2], [1, 2]], { kerb: ["K"], pace: c, beside: [] }),
  draw(Walk, "B", [[0, 1], [1, 1]], { kerb: ["K"], pace: b, beside: [] }),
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
    example("Unknown list", [edge, draw(Walk, "A", [[0, 0], [1, 0]], { kerb: ["K"] })], noVerdict("A", "missing_link")),
  ],
});
