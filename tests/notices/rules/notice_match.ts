/** Score a match with 1 anywhere, 2 more at the start and 4 more at the end. */
import { atMost, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Notice } from "../kinds.ts";

export default rule({
  id: "notice.match",
  version: 1,
  each: Notice,
  limit: atMost("maximum"),

  judge(notice) {
    const text = notice.words;
    const part = notice.part;
    if (part === null) return { value: 0, at: notice.place() };
    let count = 0;
    if (text.includes(part)) count++;
    if (text.startsWith(part)) count += 2;
    if (text.endsWith(part)) count += 4;
    return { value: count, at: notice.place() };
  },

  examples: [
    example("At both ends", [draw(Notice, "A", [[0, 0]], { words: "é🦆é", part: "é" })], fails("A", 7, [0, 0])),
    example("In the middle", [draw(Notice, "A", [[0, 0]], { words: "a🦆b", part: "🦆" })], fails("A", 1, [0, 0])),
    example("Different spelling", [draw(Notice, "A", [[0, 0]], { words: "é", part: "é" })]),
    example("Empty phrase", [draw(Notice, "A", [[0, 0]], { words: "", part: "" })], fails("A", 7, [0, 0])),
    example("Explicitly none", [draw(Notice, "A", [[0, 0]], { words: "STOP", part: null })]),
    example("No phrase", [draw(Notice, "A", [[0, 0]], { words: "STOP" })], noVerdict("A", "missing_value")),
  ],
});
