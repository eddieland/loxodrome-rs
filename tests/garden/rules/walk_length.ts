/** A walk has enough gravel path. */
import { Length, atLeast, draw, example, fails, meters, mm, rule } from "loxodrome/rules";
import { Walk } from "../kinds.ts";

const walk = (end: number) => draw(Walk, "W", [], { geometry: [[[0, 0], [1, 0]], [[5, 0], [end, 0]]] });

export default rule({
  id: "walk.length",
  version: 1,
  each: Walk,
  limit: atLeast("min_length_mm", Length),
  judge(walk) {
    return walk.geometry.length();
  },
  examples: [
    example("Two stretches make three meters", [walk(7)]),
    example("A millimeter short", [walk(6.999)], fails("W", mm(2999), [0, 0])),
    example("Leave out the four meter break", [walk(6)], fails("W", meters(2), [0, 0])),
  ],
});
