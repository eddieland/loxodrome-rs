/** Count the longest chain of corners responsible for a frame on this post. */
import { atMost, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Corner, Frame, Post, Slide } from "../kinds.ts";

const horizon = 4;
const post = draw(Post, "P", [[0, 0]]);
const frame = draw(Slide, "S", [[0, 0], [1, 0]], { posts: ["P"], corner: "A" });
const incomplete = draw(Slide, "U", [[0, 0], [0, 1]], { posts: ["P"] });
const two = [post, frame, draw(Corner, "A", [], { partOf: "B" })];
const end = draw(Corner, "B", [], { partOf: null });
const three = [...two, draw(Corner, "B", [], { partOf: "C" }), draw(Corner, "C", [], { partOf: null })];

export default rule({
  id: "post.depth",
  version: 1,
  each: Post,
  limit: atMost("max_levels"),
  horizon,

  judge(post) {
    let longest = 0;
    let unknown: Frame | null = null;
    for (const frame of post.carries) {
      if (!frame.knows("corner")) {
        unknown = frame;
        continue;
      }
      let corner = frame.corner;
      let depth = 0;
      while (corner !== null) {
        depth += 1;
        if (depth === horizon) return { value: depth, lowerBound: ["horizon", frame] };
        if (!corner.knows("partOf")) {
          unknown = frame;
          break;
        }
        corner = corner.partOf;
      }
      longest = Math.max(longest, depth);
    }
    if (unknown !== null) return { value: longest, lowerBound: ["missing_link", unknown] };
    return longest;
  },

  examples: [
    example("Two levels", [...two, end]),
    example("Three levels", three, fails("P", 3, [0, 0])),
    example("One branch is enough", [...three, incomplete], fails("P", 3, [0, 0])),
    example("The other could be longer", [...two, end, incomplete], noVerdict("P", "missing_link")),
    example("Stop after four", [...two, draw(Corner, "B", [], { partOf: "A" })], fails("P", 4, [0, 0])),
    example("A corner is part of itself", [post, frame, draw(Corner, "A", [], { partOf: "A" })], fails("P", 4, [0, 0])),
  ],
});
