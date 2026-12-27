/** Leave room between a post and every frame it does not carry. */
import { Length, atLeast, draw, emit, example, fails, meters, mm, near, rule } from "loxodrome/rules";
import { Frame, Post, Slide } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const frame = (id: string, y: number) => draw(Slide, id, [[-1, y], [1, y]], { posts: ["Q"] });

export default rule({
  id: "post.room",
  version: 1,
  each: Post,
  limit: atLeast("min_room_mm", Length),
  reach: meters(2.1),
  horizon: meters(2.1),
  shows: ["post"],

  judge(post) {
    for (const frame of near(Frame, post, meters(2.1))) {
      if (frame.linksTo(Frame.posts, post)) continue;
      const foot = frame.nearest(post.place());
      emit(frame, { value: foot.distanceTo(post.place()), at: foot, show: { post: post.place() } });
    }
    return null;
  },

  examples: [
    example(
      "Two close frames and one at the limit",
      [post, draw(Post, "Q", [[9, 0]]), frame("A", 1), frame("B", -1.499), frame("C", 1.5)],
      fails("P@A", mm(1000), [0, 1], { post: [0, 0] }),
      fails("P@B", mm(1499), [0, -1.499], { post: [0, 0] }),
    ),
    example("Its own frame", [post, draw(Slide, "S", [[0, 0], [1, 0]], { posts: ["P"] })]),
  ],
});
