/** Measure the offset of each listed post. */
import { Length, atMost, draw, emit, example, fails, mm, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

export default rule({
  id: "slide.offset",
  version: 1,
  each: Slide,
  limit: atMost("max_offset_mm", Length),

  judge(slide) {
    for (const post of slide.posts) {
      emit(post, () => ({ value: slide.distanceTo(post.place()) }));
    }
    return null;
  },

  examples: [
    example(
      "One post too far",
      [draw(Slide, "S", [[0, 0], [1, 0]], { posts: ["P", "Q"] }), draw(Post, "P", [[0, 1]]), draw(Post, "Q", [[1, 1.001]])],
      fails("S@Q", mm(1001), [0, 0]),
    ),
  ],
});
