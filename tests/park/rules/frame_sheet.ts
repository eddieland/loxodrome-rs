/** Check each installation sheet for a post entry. */
import { atLeast, draw, example, fails, noVerdict, noVerdictOn, rule } from "loxodrome/rules";
import { Frame, Slide } from "../kinds.ts";

const slide = (...posts: string[]) => draw(Slide, "S", [[0, 0], [1, 0]], { posts });

export default rule({
  id: "frame.sheet",
  version: 1,
  each: Frame,
  limit: atLeast("min_posts"),

  judge(frame) {
    if (!frame.knows("posts")) throw noVerdictOn("missing_link", frame);
    return frame.written(Frame.posts);
  },

  examples: [
    example("Missing sheet", [draw(Slide, "S", [[0, 0], [1, 0]])], noVerdict("S", "missing_link")),
    example("Blank sheet", [slide()], fails("S", 0, [0, 0])),
    example("One entry without its post", [slide("P")]),
  ],
});
