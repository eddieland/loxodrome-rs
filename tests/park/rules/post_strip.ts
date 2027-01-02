/** Two frames carried by a post must enclose one simple strip. */
import { atMost, draw, example, fails, rule } from "loxodrome/rules";
import { Post, Slide, stripCrossings } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const left = draw(Slide, "L", [[0, 0], [0, 1]], { posts: ["P"] });
const strip = (...right: [number, number][]) => [post, left, draw(Slide, "R", right, { posts: ["P"] })];

export default rule({
  id: "post.strip",
  version: 1,
  each: Post,
  limit: atMost("max_crossings"),

  judge(post) {
    const sides = post.carries;
    if (sides.length !== 2) return null;
    const places = stripCrossings(sides[0]!, sides[1]!);
    const at = places[0];
    if (at === undefined) return 0;
    return { value: places.length, at };
  },

  examples: [
    example("One frame", [post, left]),
    example("Straight strip", strip([1, 0], [1, 1])),
    example("The sides cross", strip([1, 0], [-1, 1]), fails("P", 1, [0, 0.5])),
    example("The far join cuts the right side", strip([1, 0], [1, 1.1], [1.1, 0.9]), fails("P", 1, [1, 0.9091])),
    example("The near join cuts the right side", strip([1.1, 0.1], [1, -0.1], [1, 1]), fails("P", 1, [1, 0.0909])),
    example("The sides share both corners", strip([0, 0], [1, 0.5], [0, 1])),
    example("Opposite directions cross the joins", strip([1, 1], [1, 0]), fails("P", 1, [0.5, 0.5])),
    example("One side drawn twice", strip([0, 0], [0, 1]), fails("P", 2, [0, 0])),
    example("One side fastened twice", [post, draw(Slide, "L", [[0, 0], [0, 1]], { posts: ["P", "P"] })]),
  ],
});
