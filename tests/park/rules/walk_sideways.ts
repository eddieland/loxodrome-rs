/** Count the walks reachable sideways from this one, through any number of neighbours. */
import { atMost, draw, example, fails, reachable, rule } from "loxodrome/rules";
import { Edging, Walk } from "../kinds.ts";

const route = (...beside: string[]) => [
  draw(Walk, "A", [[0, 0], [1, 0]], { beside, left: "L", right: "R" }),
  draw(Walk, "B", [[0, 1], [1, 1]], { beside: [], left: "K", right: "R" }),
  draw(Walk, "C", [[0, 2], [1, 2]], { beside: [], left: "L", right: "K" }),
  draw(Walk, "D", [[0, 3], [1, 3]], { beside: [], left: "L", right: "R" }),
  draw(Edging, "K", [[0, 1.5], [1, 1.5]]),
  draw(Edging, "L", [[0, 4], [1, 4]]),
  draw(Edging, "R", [[0, -1], [1, -1]]),
];

export default rule({
  id: "walk.sideways",
  version: 1,
  each: Walk,
  limit: atMost("max_others"),

  judge(walk) {
    const others = reachable(walk, w => w.beside.concat(w.left.rightOf, w.right.leftOf));
    return others.length;
  },

  examples: [
    example("Self and repeats, then across K", route("A", "B", "B")),
    example("Connected through B", route("D", "B"), fails("A", 3, [0, 0])),
    example("Across K the other way", route("D", "C"), fails("A", 3, [0, 0])),
  ],
});
