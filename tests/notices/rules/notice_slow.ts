/** Mark notice boards that say SLOW. */
import { atMost, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Notice } from "../kinds.ts";

export default rule({
  id: "notice.slow",
  version: 1,
  each: Notice,
  limit: atMost("maximum"),

  judge(notice) {
    return { value: notice.words.includes("SLOW") ? 1 : 0, at: notice.place() };
  },

  examples: [
    example("In the middle", [draw(Notice, "A", [[0, 0]], { words: "GO SLOW HERE" })], fails("A", 1, [0, 0])),
    example("Lower case", [draw(Notice, "A", [[0, 0]], { words: "slow" })]),
    example("Blank", [draw(Notice, "A", [[0, 0]], { words: "" })]),
    example("Unread", [draw(Notice, "A", [[0, 0]], {})], noVerdict("A", "missing_value")),
  ],
});
