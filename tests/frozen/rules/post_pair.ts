/** Leave room between posts. Report a close pair once. */
import { Length, atLeast, draw, emit, example, fails, meters, mm, near, rule } from "loxodrome/rules";
import { Post } from "../kinds.ts";

const search = meters(2);
const a = draw(Post, "A", [[0, 0]]);
export default rule({
  id: "post.pair",
  version: 1,
  each: Post,
  limit: atLeast("min_apart_mm", Length),
  reach: search,
  horizon: search,
  shows: ["other"],

  judge(post) {
    for (const other of near(Post, post, search)) {
      if (post.precedes(other)) {
        emit(other, { value: post.place().distanceTo(other.place()), show: { other: other.place() } });
      }
    }
    return null;
  },

  examples: [
    example("A meter apart", [a, draw(Post, "B", [[1, 0]])]),
    example("Two partners", [draw(Post, "C", [[-0.8, 0]]), a, draw(Post, "B", [[0.999, 0]])],
      fails("A@B", mm(999), [0, 0], { other: [0.999, 0] }), fails("A@C", mm(800), [0, 0], { other: [-0.8, 0] })),
  ],
});
