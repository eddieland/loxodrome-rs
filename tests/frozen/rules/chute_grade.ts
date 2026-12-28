/** Check the average fall of a chute. A wet surface needs a separate survey. */
import { atMost, draw, example, fails, mm, noVerdict, noVerdictOn, rule } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

const dry = (id: string, run: number, fall: number) =>
  draw(Chute, id, [[0, 0], [run, 0]], { isWet: false }, [mm(fall), mm(0)]);

export default rule({
  id: "chute.grade",
  version: 1,
  each: Chute,
  limit: atMost("max_fall_mm_for_each_m"),

  judge(chute) {
    if (chute.isWet) throw noVerdictOn("cannot_measure", chute);
    const fall = chute.geometry.heightAt(chute.start()).minus(chute.geometry.heightAt(chute.end()));
    return Math.round(fall.count("mm") / chute.length().count("m"));
  },

  examples: [
    example(
      "A vertical drop and a wet chute do not hide a steep one",
      [dry("A", 0, 500), draw(Chute, "B", [[0, 0], [1, 0]], { isWet: true }), dry("C", 1, 501)],
      noVerdict("A", "schema"),
      noVerdict("B", "cannot_measure"),
      fails("C", 501, [0, 0]),
    ),
    example("At the limit", [dry("D", 1, 500)]),
    example("No survey", [draw(Chute, "E", [[0, 0], [1, 0]])], noVerdict("E", "missing_value")),
  ],
});
