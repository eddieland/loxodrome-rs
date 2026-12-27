/** Check the clearance at every crossing of a water chute. */
import { Length, atLeast, draw, emit, example, fails, meters, mm, near, noVerdict, rule } from "loxodrome/rules";
import { Chute, crossings } from "../kinds.ts";

const ride = draw(Chute, "C", [[0, 0], [1, 0], [2, 0], [3, 0], [4, 0]], { isWet: true }, Array(5).fill(mm(2000)));
const across = (id: string, x: number, h?: number) =>
  draw(Chute, id, [[x, -1], [x, 0], [x, 1]], { isWet: false }, h === undefined ? undefined : [mm(h), mm(h), mm(h)]);

export default rule({
  id: "chute.crossings",
  version: 1,
  each: Chute,
  limit: atLeast("min_clearance_mm", Length),
  reach: meters(1),

  judge(chute) {
    if (chute.isWet) {
      for (const other of near(Chute, chute, meters(1))) {
        for (const at of crossings(chute, other)) {
          emit(other, () => ({
            value: chute.geometry.heightAt(at).minus(other.geometry.heightAt(other.nearest(at))).abs(),
            at,
          }), at);
        }
      }
    }
    return null;
  },

  examples: [
    example("Only the first partner lacks a survey", [ride, across("A", 1), across("B", 2, 501), across("D", 3, 500)],
      noVerdict("C@A#1", "missing_height"), fails("C@B#2", mm(1499), [2, 0])),
    example("The same chute crosses twice", [
      ride, draw(Chute, "B", [[1, -1], [1, 0], [1, 1], [3, 1], [3, 0], [3, -1]], { isWet: false }, Array(6).fill(mm(501))),
    ], fails("C@B#1", mm(1499), [1, 0]), fails("C@B#3", mm(1499), [3, 0])),
    example("Unknown use", [draw(Chute, "C", [[0, 0], [2, 0]])], noVerdict("C", "missing_value")),
  ],
});
