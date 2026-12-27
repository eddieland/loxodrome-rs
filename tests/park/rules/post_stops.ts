/** Deliberately faulty fixture. Indexing an empty list must stop the rule. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

export default rule({
  id: "post.stops",
  version: 1,
  each: Post,
  limit: atMost("max_posts"),

  judge(post) {
    return post.carries[0]!.posts.length;
  },

  examples: [
    example(
      "One post carries nothing",
      [
        draw(Slide, "S", [[0, 0], [4, 0]], { posts: ["Q"], ageGroup: null }),
        draw(Post, "P", [[2, 1]], { ageGroup: null }),
      ],
      fails("P", 2, [2, 1]),
    ),
  ],
});
