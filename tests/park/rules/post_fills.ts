/** Deliberately faulty fixture. Run out of steps or memory. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

function memory(): number {
  const all = [0];
  while (true) all.push(all.length);
}

export default rule({
  id: "post.fills",
  version: 1,
  each: Post,
  limit: atMost("max_posts"),

  judge(post) {
    const group = post.ageGroup;
    if (group === "all") return memory();
    while (group === "toddlers");
    return 1;
  },

  examples: [
    example(
      "Nothing to use up",
      [draw(Post, "P", [[2, 1]], { ageGroup: null }), draw(Slide, "S", [[0, 0], [4, 0]], { posts: ["Q"] })],
      fails("P", 1, [2, 1]),
    ),
  ],
});

// region lox
// severity = "info"
// max_posts = 0
// why = "So that somebody sees it"
// endregion
