/** At the first crossing, leave room under the higher chute or keep both at one level. */
import { Length, band, draw, emit, example, fails, mm, near, noVerdict, rule } from "loxodrome/rules";
import { Chute, crossings } from "../kinds.ts";

const pair = (height: number, flags: typeof Chute._values = { staffed: false }) => [
  draw(Chute, "A", [[-1, 0], [1, 0]], flags, [mm(height), mm(height)]),
  draw(Chute, "B", [[0, -1], [0, 1]], {}, [mm(0), mm(0)]),
];

export default rule({
  id: "chute.band",
  version: 1,
  each: Chute,
  limit: band("level_mm", "room_mm", Length),
  reach: mm(10),

  judge(chute) {
    for (const other of near(Chute, chute, mm(10))) {
      for (const at of crossings(chute, other)) {
        const gap = chute.geometry.heightAt(at).minus(other.geometry.heightAt(other.nearest(at)));
        if (gap > mm(0)) emit(other, { value: gap, at });
        break;
      }
    }
    return null;
  },

  examples: [
    example("One level", pair(1000)),
    example("Above", pair(1001), fails("A@B", mm(1001), [0, 0])),
    example("Below", pair(2999), fails("A@B", mm(2999), [0, 0])),
    example("Room", pair(3000)),
    example("With staff", pair(2800, { staffed: true })),
    example("Unknown", pair(1100, {}), noVerdict("A@B", "missing_value")),
    example("Either way", pair(2000, {}), fails("A@B", mm(2000), [0, 0])),
    example("Both chutes cross at the same height", pair(0)),
  ],
});
