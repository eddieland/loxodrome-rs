/** Has the inspector signed the permit? */
import { atMost, draw, example, fails, noVerdict, rule } from "loxodrome/rules";
import { Permit } from "../kinds.ts";

export default rule({
  id: "permit.signed",
  version: 1,
  each: Permit,
  limit: atMost("max_unsigned"),

  judge: (permit) => permit.signed ? 0 : 1,

  examples: [
    example("Signed", [draw(Permit, "P", [], { signed: true })]),
    example("Unsigned", [draw(Permit, "P", [], { signed: false })], fails("P", 1)),
    example("Unknown", [draw(Permit, "P", [])], noVerdict("P", "missing_value")),
  ],
});
