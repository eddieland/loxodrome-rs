/** Deliberately faulty fixture. Ask for a measurement before there is a map. */
import { atMost, example, fails, rule } from "loxodrome/rules";
import { Slide, howMany } from "../kinds.ts";

export default rule({
  id: "slide.early",
  version: 1,
  each: Slide,
  limit: atMost("max_posts"),
  judge: (slide) => slide.posts.length,
  examples: [example("It would be any number", [], fails("S", howMany([]), [0, 0]))],
});
