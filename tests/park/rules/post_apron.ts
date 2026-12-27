/** Keep pits clear of each slide where it passes a post. */
import { atMost, draw, emit, example, fails, meters, near, rule } from "loxodrome/rules";
import { Pit, Post, Slide } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const left = draw(Slide, "L", [[-1, -1], [-1, 1]]);
const right = draw(Slide, "R", [[1, -1], [1, 1]]);
const pit = draw(Pit, "A", [[-1.5, 0], [-2, 0], [-2, 1]]);

export default rule({
  id: "post.apron",
  version: 2,
  each: Post,
  limit: atMost("max_pits"),
  reach: meters(3.1),

  judge(post) {
    for (const slide of near(Slide, post, meters(2))) {
      emit(slide, () => ({
        value: near(Pit, slide.nearest(post.place()), meters(1)).length,
        at: slide.nearest(post.place()),
      }));
    }
    return null;
  },

  examples: [
    example("Clear on both sides", [post, left, right]),
    example("A pit beside the left slide", [post, left, right, pit], fails("P@L", 1, [-1, 0])),
  ],
});
