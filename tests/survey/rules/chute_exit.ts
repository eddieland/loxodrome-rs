/** Check exit height only on long park slides. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

const slide = (id: string, x: number) =>
  draw(Chute, id, [], { descent: [[0, 0, 1500], [x, 0, 300]] });

export default rule({
  id: "chute.exit",
  version: 1,
  each: Chute,
  limit: atMost("max_exit_um"),
  judge(chute) {
    const run = chute.descent;
    if (run.length().count("m") > 10) return run.end().heightUm();
    return null;
  },
  examples: [
    example("Short slide", [slide("A", 2)]),
    example("Long slide", [slide("B", 12)], fails("B", 300000, [0, 0])),
  ],
});
