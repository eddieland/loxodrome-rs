/** Mark each crossing over a frame where a survey is needed. */
import { atMost, draw, emit, example, fails, meters, mm, near, rule } from "loxodrome/rules";
import { Chute, Frame, Slide, crossings } from "../kinds.ts";

const bend = draw(Slide, "S", [[1, -1], [1, 0], [1, 1], [3, 1], [3, 0], [3, -1]]);
export default rule({
  id: "chute.surveys",
  version: 1,
  each: Chute,
  limit: atMost("max_missing"),
  reach: meters(1),

  judge(chute) {
    for (const frame of near(Frame, chute, meters(1))) {
      for (const at of crossings(chute, frame)) {
        emit(frame, () => ({ value: chute.geometry.knowsHeight(at) ? 0 : 1, at }), at);
      }
    }
    return null;
  },

  examples: [
    example("Two surveys needed", [draw(Chute, "C", [[0, 0], [1, 0], [3, 0], [4, 0]]), bend],
      fails("C@S#1", 1, [1, 0]), fails("C@S#2", 1, [3, 0])),
    example("Even zero is known", [draw(Chute, "C", [[0, 0], [4, 0]], {}, [mm(0), mm(0)]), bend]),
  ],
});
