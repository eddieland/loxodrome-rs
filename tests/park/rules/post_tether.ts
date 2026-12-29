/** How long is the tether from the start of a frame to each post? */
import { Length, atLimit, atMost, draw, example, fails, mm, noVerdict, rule } from "loxodrome/rules";
import { Frame, Post, Slide } from "../kinds.ts";

const slide = draw(Slide, "S", [[0, 0], [0, 2]], { posts: ["P"] });
export default rule({
  id: "post.tether",
  version: 1,
  each: Frame.posts,
  limit: atMost("max_tether_mm", Length, { exact: true }),

  judge(frame, post) {
    return { value: frame.start().distanceTo(post.place()), at: post.place() };
  },

  examples: [
    atLimit(example("Exactly 1.5 m", [slide, draw(Post, "P", [[0, 1.5]])]), "S/P", "max_tether_mm"),
    example("Just short", [slide, draw(Post, "P", [[1.4997, 0]])]),
    example(
      "Just long",
      [slide, draw(Post, "P", [[1.5003, 0]])],
      fails("S/P", mm(1500.3), [1.5003, 0]).within(mm(0.2)),
    ),
    example("Missing post", [slide], noVerdict("S/P", "schema")),
  ],
});
