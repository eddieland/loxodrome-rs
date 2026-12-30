/** A post stands near what it carries. */
import { Length, atMost, draw, example, fails, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Frame, Post, Slide, nearestPin } from "../kinds.ts";

const slide = (values: typeof Slide._values = {}) =>
  draw(Slide, "S", [[0, 0], [4, 0]], { ageGroup: null, posts: ["P"], ...values });
const post = (gap: number, values: typeof Post._values = {}) => draw(Post, "P", [[2, gap]], { ageGroup: null, ...values });

export default rule({
  id: "post.near",
  version: 4,
  each: Frame.posts,
  limit: atMost("max_gap_mm", Length),
  shows: ["near"],

  judge(frame, post) {
    const near = nearestPin(frame, post.place());
    return { value: post.place().distanceTo(frame), at: post.place(), show: { near } };
  },

  examples: [
    example("Equal kerb ends", [
      draw(Slide, "S", [[0, 0], [5, -5], [10, 0]], { ageGroup: null, posts: ["P"] }),
      draw(Post, "P", [[5, 5]], { ageGroup: null }),
    ], fails("S/P", mm(7071), [5, 5], { near: [0, 0] })),
    example("Half a meter", [slide(), post(0.5)]),
    example("A little more", [slide(), post(0.6)], fails("S/P", mm(600), [2, 0.6], { near: [2, 0] })),
    example("The stricter limit of both", [slide(), post(0.3, { ageGroup: "toddlers" })], fails("S/P", mm(300), [2, 0.3])),
    example(
      "Twice linked",
      [slide({ posts: ["P", "P"] }), post(1)],
      fails("S/P", meters(1), [2, 1]),
      fails("S/P", meters(1), [2, 1]),
    ),
    example(
      "Far away",
      [draw(Slide, "S", [[0, -15_000], [4, -15_000]], { ageGroup: null, posts: ["P"] }), post(15_000)],
      noVerdict("S/P", "too_short"),
    ),
    example("No post is given", [slide({ posts: [] })], noVerdict("S", "missing_link")),
    example("The post is not there", [slide()], noVerdict("S/P", "schema")),
    example(
      "Nobody knows for whom",
      [draw(Slide, "S", [[0, 0], [4, 0]], { posts: ["P"] }), post(0.3)],
      noVerdict("S/P", "missing_value"),
    ),
  ],
});
