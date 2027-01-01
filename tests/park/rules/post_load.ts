/**
 * A post carries few frames for toddlers.
 *
 * Frames marked with no age group also count. An omitted age group leaves a gap.
 */
import { below, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Post, Slide } from "../kinds.ts";

const slide = (id: string, values: typeof Slide._values) => draw(Slide, id, [[0, 0], [4, 0]], { posts: ["P"], ...values });
const post = draw(Post, "P", [[2, 1]], { ageGroup: null });

export default rule({
  id: "post.load",
  version: 1,
  each: Post,
  limit: below("crowded_at"),

  judge(post) {
    const small = post.carries.filter((frame) => frame.ageGroup !== "all");
    for (const frame of small) frame.nameInFinding();
    return small.length;
  },

  examples: [
    example("No frames", [post]),
    example("It carries nothing", [post, slide("S", { ageGroup: null, posts: ["Q"] })]),
    example("One of each", [post, slide("S", { ageGroup: "toddlers" }), slide("T", { ageGroup: "all" })]),
    example(
      "Two for toddlers",
      [post, slide("S", { ageGroup: "toddlers" }), slide("T", { ageGroup: "toddlers" })],
      fails("P", 2, [2, 1]),
    ),
    example(
      "One for nobody",
      [post, slide("S", { ageGroup: null }), slide("T", { ageGroup: "toddlers" })],
      fails("P", 2, [2, 1]),
    ),
    example("Nobody looked", [post, slide("S", {})], noVerdict("P", "missing_value")),
    example("One toddler slide fastened twice", [post, slide("S", { ageGroup: "toddlers", posts: ["P", "P"] })]),
  ],
});
