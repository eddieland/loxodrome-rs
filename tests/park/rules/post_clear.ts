/** A post stands apart from other posts and from what it does not carry. */
import { Length, atLeast, draw, example, fails, meters, mm, near, noVerdict, northUp, rule } from "loxodrome/rules";
import { Frame, Net, Post, Slide } from "../kinds.ts";

const post = (id: string, east: number) => draw(Post, id, [[east, 0]]);

export default rule({
  id: "post.clear",
  version: 5,
  each: Post,
  limit: atLeast("min_room_mm", Length),
  reach: meters(2),
  horizon: meters(2),

  judge(post) {
    const place = post.place();
    // The post itself is there too.
    if (near(Post, place, mm(300)).length > 1) return { value: mm(0), at: place };
    // On a tie, near visits frames in id order. The first free frame gets the pin.
    for (const frame of near(Frame, post, meters(2))) {
      if (frame.linksTo(Frame.posts, post)) continue;
      frame.nameInFinding();
      return { value: post.distanceTo(frame), at: frame.nearest(place) };
    }
    return null;
  },

  examples: [
    northUp(example("Fuzz ids seed 61 case 32", [
      draw(Net, "u0003", [[0, 0], [0.0001, 0]]),
      draw(Slide, "u0002", [[0, 0], [0.0001, 0]], { posts: ["u0001"] }),
      draw(Post, "u0001", [[0, 0.4999]]),
      post("u0000", 0),
    ], fails("u0000", mm(0), [0, 0]), noVerdict("u0001", "missing_link"))),
    example("A missing list comes first in a tie", [
      post("P", 0), post("Q", 9),
      draw(Net, "A", [[-1, 0], [1, 0]]),
      draw(Slide, "B", [[-1, 0], [1, 0]], { posts: ["Q"] }),
    ], noVerdict("P", "missing_link")),
    example("Filling in the first list reveals the finding", [
      post("P", 0), post("Q", 9),
      draw(Net, "A", [[-1, 0], [1, 0]], { posts: ["P"] }),
      draw(Slide, "B", [[-1, 0], [1, 0]], { posts: ["Q"] }),
    ], fails("P", mm(0), [0, 0])),
    example("One carried and one unknown block a farther fault", [
      post("P", 0), post("Q", 9),
      draw(Net, "A", [[-1, 0], [1, 0]], { posts: ["P"] }),
      draw(Slide, "B", [[-1, 0], [1, 0]]),
      draw(Slide, "C", [[-1, 1], [1, 1]], { posts: ["Q"] }),
    ], noVerdict("P", "missing_link")),
    example("Both carried so the next distance counts", [
      post("P", 0), post("Q", 9),
      draw(Net, "A", [[-1, 0], [1, 0]], { posts: ["P"] }),
      draw(Slide, "B", [[-1, 0], [1, 0]], { posts: ["P"] }),
      draw(Slide, "C", [[-1, 1], [1, 1]], { posts: ["Q"] }),
    ], fails("P", mm(1000), [0, 1])),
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
