/** The kerbs and their joins must enclose one simple area. */
import { atMost, draw, example, fails, lineThrough, mm, noVerdict, noVerdictOn, type Position, rule } from "loxodrome/rules";
import { Kerb, Walk, ownCrossings } from "../kinds.ts";

const walk = (...left: Position[]) => [
  draw(Walk, "W", [], { left: "WL", right: "WR" }),
  draw(Kerb, "WL", left),
  draw(Kerb, "WR", [[0, 0], [10, 0]]),
];

export default rule({
  id: "walk.outline",
  version: 1,
  each: Walk,
  limit: atMost("max_crossings"),

  judge(walk) {
    const left = walk.left, right = walk.right;
    for (const side of [left, right]) {
      if (side.places().every(p => side.start().distanceTo(p).equals(mm(0)))) throw noVerdictOn("too_short", side);
    }
    const ring = lineThrough(left.places().concat(right.places().toReversed(), [left.start()]));
    const hits = ownCrossings(ring);
    const at = hits[0];
    if (at === undefined) return { value: 0, at: ring.start() };
    return { value: hits.length, at };
  },

  examples: [
    example("Parallel kerbs", walk([0, 3], [10, 3])),
    example("Crossed joins", walk([10, 3], [0, 3]), fails("W", 1, [5, 1.5])),
    example("A bend crosses the right kerb twice", walk([0, 3], [5, -3], [10, 3]), fails("W", 2, [2.5, 0])),
    example("Shared start", walk([0, 0], [10, 3])),
    example("Missing kerb", walk([0, 3], [10, 3]).slice(0, 2), noVerdict("W", "schema")),
  ],
});
