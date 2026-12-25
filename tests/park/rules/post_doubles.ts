/** It counts until the number is too large, and must not go on with another one. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Post } from "../kinds.ts";

export default rule({
  id: "post.doubles",
  version: 1,
  each: Post,
  limit: atMost("max_posts"),
  judge() {
    let count = 1;
    for (let i = 0; i < 64; i++) count = count * 2;
    return count;
  },
  examples: [example("One", [draw(Post, "P", [[2, 1]])], fails("P", 1, [2, 1]))],
});
