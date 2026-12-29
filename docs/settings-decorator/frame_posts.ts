/** Count every post entry on the installation sheet. */
import { atMost, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Frame, Post, Slide } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const slide = (...posts: string[]) => draw(Slide, "S", [[0, 0], [1, 0]], { posts });
export default rule({
  id: "frame.posts",
  version: 1, severity: "warning",
  each: Frame,
  limit: atMost("max_posts", { value: 2, why: "The installation sheet has room for two entries." }),

  judge(frame) {
    return frame.written(Frame.posts);
  },

  examples: [
    example("Two entries, one post on the map", [post, slide("P", "Q")]),
    example("Repeats count", [post, slide("P", "Q", "P")], fails("S", 3, [0, 0])),
    example("No list", [draw(Slide, "S", [[0, 0], [1, 0]])], noVerdict("S", "missing_link")),
  ],
});
