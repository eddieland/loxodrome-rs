/**
 * A chute goes down little on the meter after it comes over its pit.
 *
 * If it never does, the place that is nearest to the pit counts. One that crosses itself, or that swings out by more
 * than 3 m there, is for others to look at.
 */
import { Length, atMost, draw, example, fails, meters, mm, type Position, rule } from "loxodrome/rules";
import { Chute, Pit, borderNearest, crossings, leftOf, lengthBefore, ownCrossings, placeAlong } from "../kinds.ts";

const chute = (at: Position[], heights: number[]) => draw(Chute, "C", at, { into: "P" }, heights.map(meters));
const pit = draw(Pit, "P", [[6, -1], [12, -1], [12, 1], [6, 1]]);

export default rule({
  id: "chute.enters",
  version: 1,
  each: Chute,
  limit: atMost("max_drop_mm", Length),

  judge(chute) {
    if (ownCrossings(chute).length > 0) return null;
    const pit = chute.into;
    const beside = chute.nearest(borderNearest(pit, chute.end()));
    const [place = beside] = crossings(chute, pit);
    const swing = leftOf(chute.start(), chute.end(), place);
    if (swing === null || swing.abs() > meters(3)) return null;
    const after = placeAlong(chute, lengthBefore(chute, place).plus(meters(1))) ?? chute.end();
    return { value: chute.geometry.heightAt(place).minus(chute.geometry.heightAt(after)), at: place };
  },

  examples: [
    example("Half a meter on each", [chute([[0, 0], [8, 0]], [4, 0]), pit]),
    example("One on each", [chute([[0, 0], [4, 0], [8, 0]], [4, 4, 0]), pit], fails("C", mm(1000), [6, 0])),
    example("It ends before", [chute([[0, 0], [4, 0], [5, 0]], [1, 1, 0]), pit]),
    example("Its end lies on the border", [chute([[0, 0], [6, 0]], [6, 0]), pit]),
    example("It goes through twice", [chute([[0, 0], [6.5, 0], [6.5, 2]], [13, 0, 0]), pit], fails("C", mm(1000), [6, 0])),
    example("It passes 2 m beside the pit", [chute([[0, 3], [9, 3], [9, 4]], [9, 0, 0]), pit]),
    example("It swings out", [chute([[0, 0], [6.5, 0], [6.5, 9]], [9, 9, 0]), pit]),
    example("Over itself", [chute([[0, 0], [8, 0], [8, 3], [4, 3], [4, -3]], [9, 7, 5, 3, 0]), pit]),
    example("Only half a meter remains over the pit", [chute([[5.5, 0], [6.5, 0]], [2, 0]), pit], fails("C", mm(1000), [6, 0])),
    example("It doubles back with no pit recorded", [draw(Chute, "C", [[0, 0], [1, 0], [0, 0]], {}, [mm(0), mm(0), mm(0)])]),
  ],
});
