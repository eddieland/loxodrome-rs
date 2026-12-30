/** The kerbs and their joins must enclose one simple area. */
import { atMost, draw, example, fails, lineThrough, mm, noVerdict, noVerdictOn, type Place, type Position, rule } from "loxodrome/rules";
import { Kerb, Walk, ownCrossings } from "../kinds.ts";

function side(kerb: Kerb): Place[] {
  const points = kerb.places();
  const start = kerb.start();
  if (points.every(p => start.distanceTo(p).equals(mm(0)))) throw noVerdictOn("too_short", kerb);
  return points;
}

const walk = (...left: Position[]) => [
  draw(Walk, "W", [[0, 1.5], [10, 1.5]], { left: "WL", right: "WR", kerb: ["WL", "WR"] }),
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
    const points = [...side(left)];
    for (const p of side(right).toReversed()) points.push(p);
    points.push(left.start());
    const ring = lineThrough(points);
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
