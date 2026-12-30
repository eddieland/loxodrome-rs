/** Where a post carries two frames, leave room between them all the way along. */
import { Length, atLeast, draw, example, fails, nearestGap, mm, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const left = draw(Slide, "A", [[0, 0], [4, 0]], { posts: ["P"] });
const right = (start: number, end: number) => draw(Slide, "B", [[4, end], [0, start]], { posts: ["P"] });

export default rule({
  id: "post.passage",
  version: 2,
  each: Post,
  limit: atLeast("min_gap_mm", Length),
  shows: ["beside"],

  judge(post) {
    const frames = post.carries;
    if (frames.length !== 2) return null;
    const least = nearestGap(frames[0]!, frames[1]!).minPin();
    return { value: least.value, at: least.at, show: { beside: least.beside } };
  },

  examples: [
    example("Both arms are equally close", [
      post,
      draw(Slide, "A", [[0.5, 0.5], [0.5, 2]], { posts: ["P"] }),
      draw(Slide, "B", [[0, 0], [0.5, -0.5], [1, 0]], { posts: ["P"] }),
    ], fails("P", mm(707), [0.5, 0.5], { beside: [0, 0] })),
    example("No frames", [post]),
    example("At the limit", [post, left, right(1, 1)]),
    example("A millimeter too little at the start", [post, left, right(0.999, 2)],
      fails("P", mm(999), [0, 0], { beside: [0, 0.999] })),
    example("They cross between drawn places", [post, left, right(-1, 1)],
      fails("P", mm(0), [2, 0], { beside: [2, 0] })),
    example("A detour before the pinch", [
      post,
      draw(Slide, "A", [[0, 0], [12, 0]], { posts: ["P"] }),
      draw(Slide, "B", [[0, 2], [2, 2], [2, 8], [4, 8], [4, 2], [9, 0.5], [12, 2]], { posts: ["P"] }),
    ], fails("P", mm(500), [9, 0], { beside: [9, 0.5] })),
    example("One frame", [post, left]),
  ],
});
