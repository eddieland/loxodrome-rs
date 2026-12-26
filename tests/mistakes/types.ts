// What the types refuse. `mistakes.mjs` wants a message on each line that ends with `wrong`.
import { Length, atLeast, draw, nearestGap, heights, meters, mm, rule } from "loxodrome/rules";
import { type Chute, Frame, Net, type Pit, Post, Weight, sand, total } from "../park/kinds.ts";

export const weight = (net: Net) => net.testedWith.plus(mm(3)); // wrong
export const bareCut = (net: Net) => nearestGap(net, net).upTo(12).length(); // wrong
export const bareLimit = (net: Net) => nearestGap(net, net).shareBelow(850); // wrong
export const bareTrim = (net: Net) => heights(net).trim(1).maxRate(); // wrong
export const heavyLimit = (net: Net) => nearestGap(net, net).shareBelow(new Weight(1, "kg")); // wrong
export const unit = new Weight(3, "ton"); // wrong
export const text = (net: Net) => net.ageGroup === "todlers"; // wrong
export const none = (net: Net) => net.corner.nameInFinding(); // wrong
export const wrongKind = (pit: Pit) => sand(pit); // wrong
export const noDepth = (chute: Chute) => sand(chute).plus(mm(3)); // wrong
export const noLength = (net: Net) => total([new Weight(1, "kg")], 1, false, net, 1); // wrong
export const drawn = draw(Net, "N", [], { testedWith: meters(1) }); // wrong
export const other = rule({
  id: "net.other",
  version: 1,
  each: Net,
  limit: atLeast("min_weight_kg", Weight),
  judge: () => mm(3), // wrong
  examples: [],
});
export const ends = rule({
  id: "net.ends",
  version: 1,
  each: Frame.posts, // wrong
  limit: atLeast("min_mm", Length),
  judge: (frame: Frame, post: Net) => frame.distanceTo(post.start()), // wrong
  examples: [],
});
export const fine = rule({
  id: "net.fine",
  version: 1,
  each: Frame.posts,
  limit: atLeast("min_mm", Length),
  judge: (frame: Frame, post: Post) => frame.distanceTo(post.place()),
  examples: [],
});
