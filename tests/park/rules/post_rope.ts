/** One rope of 10 m reaches from a post along all that it carries. */
import { Length, atMost, draw, example, fails, meters, northUp, rule } from "loxodrome/rules";
import { Post, Slide, rope } from "../kinds.ts";

const post = draw(Post, "P", [[0, 0]]);
const slide = (id: string, ...at: [number, number][]) => draw(Slide, id, at, { posts: ["P"] });
// Drawn towards the post, so a rope takes it the other way.
const first = slide("S", [4, 0], [1, 0]);

export default rule({
  id: "post.rope",
  version: 2,
  each: Post,
  limit: atMost("max_rope_m", Length),

  judge(post) {
    if (!post.carries.length) return null;
    const line = rope(post.carries, post.place());
    return { value: line.length(), at: line.end() };
  },

  examples: [
    // Centre the post to keep the tie at every test longitude.
    northUp(example("Fuzz ids seed 61 case 26", [
      draw(Slide, "u0002", [[-5, 0], [-5, 0.125], [6, 0]], { posts: ["u0000"] }),
      draw(Slide, "u0001", [[5, 0], [5, 1]], { posts: ["u0000"] }),
      draw(Post, "u0000", [[0, 0]]),
    ], fails("u0000", meters(18), [5, 1]))),
    // 1 m to the first, 3 along it, 3 to the second and 5 along that.
    example("Too far along two", [post, slide("T", [4, 3], [9, 3]), first], fails("P", meters(12), [9, 3])),
    example("Two meters less", [post, slide("T", [4, 3], [7, 3]), first]),
    example("It carries nothing", [post, draw(Slide, "S", [[0, 0], [90, 0]], { posts: ["Q"] })]),
    example("One six-meter slide fastened twice", [post, draw(Slide, "S", [[1, 0], [7, 0]], { posts: ["P", "P"] })]),
  ],
});
