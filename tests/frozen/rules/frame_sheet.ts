/** Require at least one page in the installation sheet. */
import { above, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Frame, Slide } from "../kinds.ts";

const line = [[0, 0], [1, 0]] as const;

export default rule({
  id: "frame.sheet",
  version: 1,
  each: Frame,
  limit: above("blank_at"),
  judge: (frame) => frame.pages,
  examples: [
    example("Missing count", [draw(Slide, "S", line)], noVerdict("S", "missing_value")),
    example("Blank sheet", [draw(Slide, "S", line, { pages: 0 })], fails("S", 0, [0, 0])),
    example("One page", [draw(Slide, "S", line, { pages: 1 })]),
  ],
});
