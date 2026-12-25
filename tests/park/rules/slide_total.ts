/** What it measures means nothing. It passes and gets all that a measurement can take and give. */
import { Length, atMost, draw, example, fails, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Post, Slide, closest, forToddlers, howMany, leaning, total } from "../kinds.ts";

const slide = (...posts: string[]) => draw(Slide, "S", [[0, 0], [2, 0]], { posts });
const post = (id: string, values: typeof Post._values = {}) => draw(Post, id, [[0, 0]], values);
const toddlers = (id: string) => post(id, { ageGroup: "toddlers" });

export default rule({
  id: "slide.total",
  version: 1,
  each: Slide,
  limit: atMost("max_total_mm", Length),

  judge(slide) {
    const posts = leaning(slide, slide.start());
    const isTwice = forToddlers(posts);
    // Below 0 for more than three.
    const times = 3 - howMany(posts);
    const value = total([mm(100), mm(200)], times, isTwice, slide, 0.5);
    return { value, at: closest(posts, slide.places()).place() };
  },

  examples: [
    example("Four times and half of its length", [slide("P"), toddlers("P")], fails("S", mm(2200), [0, 0])),
    example("Once and half of its length", [slide("P", "Q"), toddlers("P"), post("Q", { ageGroup: null })]),
    example("Nobody knows for whom", [slide("P", "Q"), toddlers("P"), post("Q")], noVerdict("S", "missing_value")),
    example("Longer", [
      draw(Slide, "S", [[0, 0], [0, 2], [2, 2]], { posts: ["P", "P"] }),
      post("P", { ageGroup: "all" }),
    ], fails("S", meters(2.3), [0, 0])),
  ],
});
