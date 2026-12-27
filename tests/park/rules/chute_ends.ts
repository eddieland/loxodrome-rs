/**
 * A chute ends low over the sand.
 *
 * Deep sand allows for more, and water for half as much. Where it does not end in the pit, or there is no sand, others
 * have to look.
 */
import { Length, atMost, draw, example, fails, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Chute, Pit } from "../kinds.ts";

const bare = (heights?: number[], values: typeof Chute._values = {}) =>
  draw(Chute, "C", [[0, 0], [4, 0]], { into: "P", isWet: false, ...values }, heights?.map(meters));
const chute = (height: number, values: typeof Chute._values = {}) => bare([2, height], values);
const pit = (east: number, values: typeof Pit._values = {}) =>
  draw(Pit, "P", [[east - 1, -1], [east + 1, -1], [east + 1, 1], [east - 1, 1]], { depth: mm(200), ...values });

export default rule({
  id: "chute.ends",
  version: 1,
  each: Chute,
  limit: atMost("max_fall_mm", Length),

  judge(chute) {
    const pit = chute.into;
    const end = chute.end();
    if (!pit.holds(end)) return null;
    const depth = pit.depth;
    if (depth === null) return null;
    let height = chute.geometry.heightAt(end);
    if (chute.isWet) height = height.times(2);
    return { value: height.minus(depth).max(mm(0)), at: end };
  },

  examples: [
    example("Low enough", [chute(0.5), pit(4)]),
    example("Too high", [chute(0.6), pit(4)], fails("C", mm(400), [4, 0])),
    example("Lower than the sand is deep", [chute(0.1), pit(4)]),
    example("Fast with water", [chute(0.3, { isWet: true }), pit(4)], fails("C", mm(400), [4, 0])),
    example("Its top is over the pit", [chute(1), pit(0)]),
    example("There is no sand", [chute(1), pit(4, { depth: null })]),
    example("Nobody looked for sand", [chute(1), draw(Pit, "P", [[3, -1], [5, -1], [4, 1]])], noVerdict("C", "missing_value")),
    example("Nobody measured how high it is", [bare(), pit(4)], noVerdict("C", "missing_height")),
    example("There is no such pit", [chute(1)], noVerdict("C", "missing_thing")),
  ],
});
