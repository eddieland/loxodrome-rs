/** Mark signs that say SLOW. */
import { atMost, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Sign } from "../kinds.ts";

export default rule({
  id: "sign.slow",
  version: 1,
  each: Sign,
  limit: atMost("maximum"),

  judge(sign) {
    return { value: sign.words.includes("SLOW") ? 1 : 0, at: sign.place() };
  },

  examples: [
    example("In the middle", [draw(Sign, "A", [[0, 0]], { words: "GO SLOW HERE" })], fails("A", 1, [0, 0])),
    example("Lower case", [draw(Sign, "A", [[0, 0]], { words: "slow" })]),
    example("Blank", [draw(Sign, "A", [[0, 0]], { words: "" })]),
    example("Unread", [draw(Sign, "A", [[0, 0]], {})], noVerdict("A", "missing_value")),
  ],
});
