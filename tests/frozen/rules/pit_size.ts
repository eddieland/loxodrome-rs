/** A pit has room, seen from above. */
import { atLeast, draw, example, fails, rule } from "loxodrome/rules";
import { Pit } from "../kinds.ts";

/** 2 m wide. */
const pit = (north: number) => draw(Pit, "P", [[0, 0], [2, 0], [2, north], [0, north]]);

export default rule({
  id: "pit.size",
  version: 1,
  each: Pit,
  // 1 square meter is 100 square decimeters. A corner lies on 0.1 mm, so smaller units would count that.
  limit: atLeast("min_size_dm2"),

  judge(pit) {
    return Math.round(pit.geometry.squareMeters() * 100);
  },

  examples: [
    example("4 square meters", [pit(2)]),
    example("Two square decimeters less", [pit(1.99)], fails("P", 398, [0, 0])),
    example("Half of a square", [draw(Pit, "P", [[0, 0], [2, 0], [0, 2]])], fails("P", 200, [0, 0])),
  ],
});
