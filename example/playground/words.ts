// Words that rules about a playground share, and what their examples draw.

import { type Drawn, type Length, draw } from "loxodrome/rules";
import { Swing } from "./kinds.ts";

/** The part of the beam that each seat has. */
export function room(swing: Swing): Length {
  return swing.length().dividedBy(swing.seats);
}

/** A swing of an example, whose beam leads east from 0, 0. Without `seats`, nobody counted them. */
export function drawSwing(id: string, beam: Length, values: typeof Swing._values): Drawn {
  return draw(Swing, id, [[0, 0], [beam.count("m"), 0]], { ageGroup: "all", ...values });
}
