/** No part of a chute drops far, less what the sand at its end softens. */
import { atMost, draw, example, fails, Length, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Chute, Pit, drops, sand, steepest } from "../kinds.ts";

const bare = draw(Chute, "C", [[0, 0], [2, 0]], { into: "P" });
const chute = (...heights: number[]) => draw(Chute, "C", [[0, 0], [2, 0], [4, 0]], { into: "P" }, heights.map(meters));
const pit = (values: typeof Pit._values = {}) => draw(Pit, "P", [[4, -1], [6, -1], [6, 1], [4, 1]], values);
const deep = (depth: Length | null) => pit({ depth });

export default rule({
  id: "chute.drops",
  version: 1,
  each: Chute,
  limit: atMost("max_drop_mm", Length),

  judge(chute) {
    const place = steepest(chute);
    if (place === null) return null;
    const most = drops(chute).reduce((one, other) => one.max(other));
    return { value: most.minus(sand(chute) ?? mm(0)), at: place };
  },

  examples: [
    example("In two halves", [chute(3, 1.5, 0), deep(null)]),
    example("All at once at its end", [chute(2, 1.9, 0), deep(null)], fails("C", mm(1900), [2, 0])),
    example("Into deep sand", [chute(2, 1.9, 0), deep(mm(400))]),
    example("Into some sand", [chute(2, 0.2, 0), deep(mm(200))], fails("C", mm(1600), [0, 0])),
    example("It is flat", [chute(1, 1, 1)]),
    example("Nobody knows how deep the sand is", [chute(2, 1, 0), pit()], noVerdict("C", "missing_value")),
    example("Nobody measured how high it is", [bare, deep(null)], noVerdict("C", "missing_height")),
  ],
});
