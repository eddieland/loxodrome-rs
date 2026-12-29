/** Deliberately faulty fixture. Spend more than the usual step budget. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Post } from "../kinds.ts";

export default rule({
  id: "post.counts",
  version: 1,
  each: Post,
  limit: atMost("max_ones"),

  judge() {
    let count = 0;
    while (count < 100_000_000) count += 1;
    return Math.round(count / 100_000_000);
  },

  examples: [example("Any post", [draw(Post, "P", [[2, 1]], {})], fails("P", 1, [2, 1]))],
});

// region lox
// severity = "info"
// max_ones = 0
// why = "So that somebody sees that it ran"
// endregion
