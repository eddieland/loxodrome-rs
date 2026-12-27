/**
 * Seats of a swing hang far enough apart.
 *
 * The rule measures the length of the beam, seen from above, and divides it by the
 * number of seats. A swing with zero seats has no comparison.
 */
import { Length, atLeast, draw, example, fails, meters, mm, noVerdict, rule } from "loxodrome/rules";
import { Swing } from "../kinds.ts";
import { drawSwing, room } from "../words.ts";

export default rule({
  id: "swing.room",
  version: 1,
  each: Swing,
  limit: atLeast("min_room_mm", Length),

  judge(swing) {
    if (swing.seats === 0) return null;
    return room(swing);
  },

  examples: [
    example("Two seats on 2.4 m, which is just enough", [drawSwing("A", mm(2_400), { seats: 2 })]),
    example("Two seats on 2.398 m", [drawSwing("A", mm(2_398), { seats: 2 })], fails("A", mm(1_199), [0, 0])),
    example("One meter for each toddler is enough", [drawSwing("A", meters(2), { seats: 2, ageGroup: "toddlers" })]),
    example(
      "Nobody said who it is for",
      [drawSwing("A", meters(2), { seats: 2, ageGroup: null })],
      fails("A", meters(1), [0, 0]),
    ),
    example(
      "The beam is bent: 3 m and 4 m, for five seats",
      [draw(Swing, "A", [[0, 0], [3, 0], [3, 4]], { seats: 5, ageGroup: "all" })],
    ),
    example("The seats are gone", [drawSwing("A", meters(1), { seats: 0 })]),
    example("Nobody counted the seats", [drawSwing("A", meters(1), {})], noVerdict("A", "missing_value")),
  ],
});
