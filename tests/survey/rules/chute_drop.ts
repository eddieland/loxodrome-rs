/** Limit the vertical drop from the slide platform to the exit. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

const slide = (id: string, start: number) =>
  draw(Chute, id, [], { descent: [[0, 0, start], [3, 1, 70]] });

export default rule({
  id: "chute.drop",
  version: 1,
  each: Chute,
  limit: atMost("max_drop_um"),
  judge(chute) {
    const descent = chute.descent;
    return { value: descent.start().heightUm() - descent.end().heightUm(), at: descent.end() };
  },
  examples: [
    example("At the limit", [slide("A", 1320)]),
    example("One mm over", [slide("B", 1321)], fails("B", 1251000, [3, 1])),
  ],
});
