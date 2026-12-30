/** Keep the pace down from the first kerb. */
import { atMost, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Kerb, Walk } from "../kinds.ts";

const edge = draw(Kerb, "K", [[2, 0], [3, 0]]);
export default rule({
  id: "walk.pace",
  version: 1,
  each: Walk,
  limit: atMost("max_pace"),

  judge(walk) {
    return { value: walk.pace, at: walk.kerb[0].start() };
  },

  examples: [
    example("At the limit", [draw(Walk, "W", [[0, 0], [1, 0]], { pace: 100, kerb: ["K"] }), edge]),
    example("Too fast", [draw(Walk, "W", [[0, 0], [1, 0]], { pace: 101, kerb: ["K"] }), edge], fails("W", 101, [2, 0])),
    example("No kerb", [draw(Walk, "A/B", [[0, 0], [1, 0]], { pace: 100, kerb: [] })], noVerdict("A%2FB", "schema")),
    example("No list", [draw(Walk, "W", [[0, 0], [1, 0]], { pace: 100 })], noVerdict("W", "schema")),
    example("Missing row", [draw(Walk, "W", [[0, 0], [1, 0]], { pace: 100, kerb: ["K"] })], noVerdict("W", "schema")),
  ],
});
