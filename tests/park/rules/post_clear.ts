/** A post stands apart from other posts and from what it does not carry. */
import { Length, atLeast, draw, example, fails, meters, mm, near, noVerdict, northUp, rule } from "loxodrome/rules";
import { Frame, Net, Post, Slide } from "../kinds.ts";

const post = (id: string, east: number) => draw(Post, id, [[east, 0]]);

export default rule({
  id: "post.clear",
  version: 2,
  each: Post,
  limit: atLeast("min_room_mm", Length),
  reach: meters(2),
  horizon: meters(2),

  judge(post) {
    const place = post.place();
    // The post itself is there too.
    if (near(Post, place, mm(300)).length > 1) return { value: mm(0), at: place };
    for (const frame of near(Frame, post, meters(2))) {
      if (frame.linksTo(Frame.posts, post)) continue;
      const gap = post.distanceTo(frame);
      // Read every tie, even an unknown link, without asking about farther frames.
      let tied = false;
      for (const other of near(Frame, post, gap)) {
        if (!other.equals(frame) && !other.linksTo(Frame.posts, post)) tied = true;
      }
      if (tied) return { value: gap, at: place };
      frame.nameInFinding();
      return { value: gap, at: frame.nearest(place) };
    }
    return null;
  },

  examples: [
    northUp(example("Fuzz ids seed 61 case 32", [
      draw(Net, "u0003", [[0, 0], [0.0001, 0]]),
      draw(Slide, "u0002", [[0, 0], [0.0001, 0]], { posts: ["u0001"] }),
      draw(Post, "u0001", [[0, 0.4999]]),
      post("u0000", 0),
    ], noVerdict("u0000", "missing_link"), noVerdict("u0001", "missing_link"))),
    example("Just inside the post search", [post("P", 0), draw(Post, "Q", [[0, 0.2995]])],
      fails("P", mm(0), [0, 0]), fails("Q", mm(0), [0, 0.2995])),
    example("Just outside the post search", [post("P", 0), draw(Post, "Q", [[0, 0.3005]])]),
    example(
      "The nearest one of any kind that it does not carry",
      [
        post("P", 0),
        draw(Slide, "S", [[0, 0], [4, 0]], { posts: ["P"] }),
        draw(Net, "N", [[-1, 1], [1, 1]], { posts: ["Q"] }),
        draw(Slide, "T", [[-1, -1.4], [1, -1.4]], { posts: ["Q"] }),
        post("Q", -9),
      ],
      fails("P", mm(1000), [0, 1]),
    ),
    example("Far enough, and beyond what it looks at", [
      post("P", 0),
      draw(Net, "N", [[-1, 1.6], [1, 1.6]], { posts: ["Q"] }),
      draw(Slide, "T", [[-1, -3], [1, -3]], { posts: ["Q"] }),
      post("Q", -9),
    ]),
    example("Two posts in one place", [post("P", 0), post("Q", 0.2)], fails("P", mm(0), [0, 0]), fails("Q", mm(0), [0.2, 0])),
  ],
});
