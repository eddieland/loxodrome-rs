/** Check the chute survey for a wrong height, either a bump or a hollow. */
import { Length, atMost, draw, example, fails, heights, mm, noVerdict, rule } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

const survey = (middle: number) => [
  draw(Chute, "C", [[0, 0], [0.3, 0], [0.4, 0], [0.5, 0], [0.8, 0]], {}, [100, 100, middle, 100, 100].map(mm)),
];

export default rule({
  id: "chute.spike",
  version: 1,
  each: Chute,
  limit: atMost("max_deviation_mm", Length),
  judge(chute) {
    const second = heights(chute).changeOver(mm(200)).changeOver(mm(200));
    const bump = second.min();
    const hollow = second.max();
    if (hollow.value > mm(0).minus(bump.value)) {
      return { value: hollow.value.times(0.5), at: hollow.beside };
    }
    return { value: bump.value.times(-0.5), at: bump.beside };
  },

  examples: [
    example("Bump", survey(120), fails("C", mm(20), [0.4, 0])),
    example("Hollow", survey(80), fails("C", mm(20), [0.4, 0])),
    example("At the limit", survey(115)),
    example("Just above", survey(116), fails("C", mm(16), [0.4, 0])),
    example("Even slope", [draw(Chute, "C", [[0, 0], [0.8, 0]], {}, [160, 0].map(mm))]),
    example("Bend", [draw(Chute, "C", [[0, 0], [0.4, 0], [0.8, 0]], {}, [120, 80, 0].map(mm))]),
    example("Step", [draw(Chute, "C", [[0, 0], [0.3, 0], [0.4, 0], [0.55, 0]], {}, [100, 100, 0, 0].map(mm))],
      fails("C", mm(50), [0.2, 0])),
    example("Missing height", [draw(Chute, "C", [[0, 0], [0.8, 0]])], noVerdict("C", "missing_height")),
    example("Short", [draw(Chute, "C", [[0, 0], [0.3, 0]], {}, [100, 100].map(mm))], noVerdict("C", "too_short")),
  ],
});
