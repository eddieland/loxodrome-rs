/** Count every mounting on a post and mark the first frame. */
import { atMost, draw, example, fails, incoming, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const first = draw(Slide, "Z", [[1, 0], [2, 0]], { posts: ["P"] });
const last = (...posts: string[]) => draw(Slide, "A", [[3, 0], [4, 0]], { posts });

export default rule({
  id: "post.entries",
  version: 1,
  each: Post,
  limit: atMost("max_entries"),

  judge(post) {
    const frames = incoming(post, Post.carries);
    if (!frames.length) return 0;
    return { value: frames.length, at: frames[0]!.start() };
  },

  examples: [
    example("No frame", [post]),
    example("One mounting", [post, first]),
    example("Two on one frame", [post, last("P", "P")], fails("P", 2, [3, 0])),
    example("First row wins", [post, first, last("P")], fails("P", 2, [1, 0])),
  ],
});
