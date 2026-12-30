/** Mark a short walk halfway between the middles of its kerbs. */
import { Length, type Line, type Place, atLeast, draw, example, fails, lineThrough, mm, noVerdict, noVerdictOn, rule } from "loxodrome/rules";
import { Kerb, Walk, placeAlong } from "../kinds.ts";

function half(line: Line): Place {
  const middle = placeAlong(line, line.length().times(0.5));
  if (middle === null) throw noVerdictOn("too_short", line);
  return middle;
}

const walk = (length: number, width = 3) => [
  draw(Walk, "W", [[0, width / 2], [length, width / 2]], { left: "WL", right: "WR", kerb: ["WL", "WR"] }),
  draw(Kerb, "WL", [[0, width], [length, width]]),
  draw(Kerb, "WR", [[0, 0], [length, 0]]),
];

export default rule({
  id: "walk.middle",
  version: 1,
  each: Walk,
  limit: atLeast("min_length_mm", Length),

  judge(walk) {
    const left = walk.left, right = walk.right;
    for (const side of [left, right]) {
      if (side.places().every(p => side.start().distanceTo(p).equals(mm(0)))) throw noVerdictOn("too_short", side);
    }
    const across = lineThrough([half(left), half(right)]);
    return { value: left.length().plus(right.length()).times(0.5), at: half(across) };
  },

  examples: [
    example("Just long enough", walk(3)),
    example("One millimetre short", walk(2.999), fails("W", mm(2999), [1.4995, 1.5])),
    example("Two metres", walk(2), fails("W", mm(2000), [1, 1.5])),
    example("Coincident middles", walk(3, 0), noVerdict("W", "too_short")),
  ],
});
