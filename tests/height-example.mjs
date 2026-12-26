// An author can lose precision even before the example reaches the engine.
import assert from "node:assert/strict";
import { scripts } from "../typescript/scripts-in-node.mjs";

const { _said, draw, example, mm, meters } = await import(scripts(""));
const kind = { _table: "chute" };
const heights = (end) => {
  const line = draw(kind, "C", [[0, 0], [1, 0]], {}, [mm(0), end]);
  const rule = { each: kind, limit: {}, examples: [example("Small step", [line])] };
  return _said(rule, {}).examples[0].things[0].values.heights;
};
assert.equal(heights(meters(1.000001))[1].count, 1000001);
for (const end of [mm(0.0001), mm(1).plus(mm(-0.0005))]) {
  assert.throws(() => heights(end), /Small step.*chute C.*heights\[1\].*micrometer/);
}
