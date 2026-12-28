/** Both ends of a ride must be low enough. */
import { Length, also, atMost, draw, example, fails, input, mm, noVerdict, rule, setting } from "loxodrome/rules";
import { Chute } from "../kinds.ts";

const ride = (start: number, end: number, flags: typeof Chute._values = {}) =>
  draw(Chute, "C", [[0, 0], [2, 0]], flags, [mm(start), mm(end)]);
const alone = (start: number, end: number) => ride(start, end, { staffed: false, hasRail: false });

export default rule({
  id: "chute.run",
  version: 1,
  each: Chute,
  limit: atMost("max_start_mm", Length),
  numbers: [input("min_run_mm", Length), atMost("max_end_mm", Length)],

  judge(chute) {
    if (mm(Math.round(chute.geometry.length().count("mm"))) < setting("min_run_mm", Length)) return null;
    also("max_end_mm", chute.geometry.heightAt(chute.end()));
    return chute.geometry.heightAt(chute.start());
  },

  examples: [
    example("At both limits", [alone(2000, 300)]),
    example("High platform", [alone(2001, 300)], fails("C", mm(2001), [0, 0], {}, "max_start_mm")),
    example("High exit", [alone(1900, 301)], fails("C", mm(301), [0, 0], {}, "max_end_mm")),
    example("Both high", [alone(2001, 301)], fails("C", mm(2001), [0, 0], {}, "max_start_mm")),
    example("Staff", [ride(1800, 450, { staffed: true })]),
    example("Rail", [ride(1800, 450, { hasRail: true })]),
    example("Either might help", [ride(1800, 301)], noVerdict("C", "missing_value")),
    example("Too high either way", [ride(1800, 451)], fails("C", mm(451), [0, 0], {}, "max_end_mm")),
    example("Short step", [draw(Chute, "C", [[0, 0], [0.999, 0]])]),
    example("Just long enough", [draw(Chute, "C", [[0, 0], [1, 0]])], noVerdict("C", "missing_height")),
  ],
});
