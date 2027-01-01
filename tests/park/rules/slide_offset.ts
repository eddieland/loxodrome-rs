/** Measure the offset once per distinct post, even on a repeated link. */
import { Length, atMost, draw, emit, example, fails, mm, northUp, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

export default rule({
  id: "slide.offset",
  version: 2,
  each: Slide,
  limit: atMost("max_offset_mm", Length),

  judge(slide) {
    const seen: Post[] = [];
    for (const post of slide.posts) {
      if (seen.some((one) => one.equals(post))) continue;
      seen.push(post);
      emit(post, () => ({ value: slide.distanceTo(post.place()) }));
    }
    return null;
  },

  examples: [
    northUp(example("Fuzz stop seed 61 case 0", [
      draw(Slide, "t2_2", [[0, 0], [0, 0.0001]], { posts: ["t3_0", "t3_0"] }), draw(Post, "t3_0", [[0, 0]]),
    ])),
    example(
      "One post too far",
      [draw(Slide, "S", [[0, 0], [1, 0]], { posts: ["P", "Q", "P", "Q"] }), draw(Post, "P", [[0, 1]]), draw(Post, "Q", [[1, 1.001]])],
      fails("S@Q", mm(1001), [0, 0]),
    ),
    example("The only post is two meters away", [
      draw(Slide, "S", [[0, 0], [1, 0]], { posts: ["P"] }),
      draw(Post, "P", [[0, 2]]),
    ], fails("S@P", mm(2000), [0, 0])),
  ],
});
