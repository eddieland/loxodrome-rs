/** A net was tested with enough. */
import { atLeast, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Corner, Net, Weight } from "../kinds.ts";

const kg = (count: number) => new Weight(count, "kg");
const net = (values: typeof Net._values) => draw(Net, "N", [[0, 0], [4, 0]], { corner: null, ageGroup: "all", ...values });
const corners = [draw(Corner, "old", [], { partOf: null }), draw(Corner, "new", [], { partOf: "old" })];

export default rule({
  id: "net.tested",
  version: 1,
  each: Net,
  limit: atLeast("min_weight_kg", Weight),

  judge: (net) => net.testedWith,

  examples: [
    example("Enough", [net({ testedWith: new Weight(199_500, "g") })]),
    example("Not enough", [net({ testedWith: kg(199) })], fails("N", kg(199), [0, 0])),
    example("Toddlers weigh less", [net({ testedWith: kg(50), ageGroup: "toddlers" })]),
    example("Nobody looks in the old corner", [...corners, net({ testedWith: kg(1), corner: "old" })]),
    example("But in the new one in it", [...corners, net({ testedWith: kg(80), corner: "new" })]),
    example(
      "Where both hold, theirs holds",
      [...corners, net({ testedWith: kg(19), corner: "new", ageGroup: "toddlers" })],
      fails("N", kg(19), [0, 0]),
    ),
    example("The corner is not on the map", [net({ testedWith: kg(80), corner: "new" })], noVerdict("N", "schema")),
    example("Nobody tested it", [net({})], noVerdict("N", "missing_value")),
  ],
});
