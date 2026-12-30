/** A chute does not head south, as a whole or at its end. Measured from north, to either side. */
import { atMost, draw, example, fails, northUp, type Position, rule } from "loxodrome/rules";
import { Angle, Chute, angleBetween, directionDeg, lineDirectionDeg } from "../kinds.ts";

const chute = (...at: Position[]) => draw(Chute, "C", at);
const deg = (count: number) => new Angle(count, "deg");

export default rule({
  id: "chute.shade",
  version: 1,
  each: Chute,
  limit: atMost("max_turn_deg", Angle),

  judge(chute) {
    const whole = directionDeg(chute.start(), chute.end());
    if (whole === null) return null;
    const atEnd = lineDirectionDeg(chute, chute.end());
    const turn = angleBetween(0, whole).max(angleBetween(0, atEnd));
    // Keep this rule's original rounding to whole millidegrees.
    return { value: new Angle(turn.count("mdeg"), "mdeg"), at: chute.end() };
  },

  examples: [
    northUp(example("To the north", [chute([0, 0], [0, 5])])),
    northUp(example("To the west", [chute([0, 0], [-5, 0])])),
    northUp(example("To the south", [chute([0, 0], [0, -5])], fails("C", deg(180), [0, -5]))),
    northUp(example("To the south and west", [chute([0, 0], [-5, -5])], fails("C", deg(135), [-5, -5]))),
    northUp(example("Only its end turns south", [chute([0, 0], [0, 9], [3, 9], [3, 6])], fails("C", deg(180), [3, 6]))),
    northUp(example("It ends where it starts", [chute([0, 0], [3, 0], [3, 3], [0, 0])])),
  ],
});
