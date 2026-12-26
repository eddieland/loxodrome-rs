/** Where a post carries two frames, leave room between them all the way along. */
import { Length, atLeast, draw, example, fails, gap, mm, noVerdict, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const left = draw(Slide, "A", [[0, 0], [4, 0]], { posts: ["P"] });
const right = (start: number, end: number) => draw(Slide, "B", [[4, end], [0, start]], { posts: ["P"] });

export default rule({
  id: "post.passage",
  version: 1,
  each: Post,
  limit: atLeast("min_gap_mm", Length),
  shows: ["beside"],

  judge(post) {
    const frames = post.carries;
    if (frames.length !== 2) return null;
    const least = gap(frames[0]!, frames[1]!).min();
    return { value: least.value, at: least.at, show: { beside: least.beside } };
  },

  examples: [
    example("At the limit", [post, left, right(1, 1)]),
    example("A millimeter too little at the start", [post, left, right(0.999, 2)],
      fails("P", mm(999), [0, 0], { beside: [0, 0.999] })),
    example("They cross between drawn places", [post, left, right(-1, 1)],
      fails("P", mm(0), [2, 0], { beside: [2, 0] })),
    example("One frame", [post, left]),
    example("Nobody knows what it carries", [post], noVerdict("P", "missing_link")),
  ],
});
