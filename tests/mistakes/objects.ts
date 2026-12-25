// TypeScript has nothing against any of this. `mistakes.mjs` wants a message on each line that ends with `wrong`.
import { type Length, mm } from "loxodrome/rules";
import { type Frame, Net, type Post, Slide } from "../park/kinds.ts";

let seen = 0; // wrong

export function mistakes(frame: Frame, post: Post, a: Length, b: Length): unknown[] {
  const lengths = [a, b];
  if (a) lengths.pop(); // wrong
  const posts = new Set();
  const names = new Set<string>();
  seen += 1;
  return [
    a === b, // wrong
    a !== b, // wrong
    frame.posts[0] === post, // wrong
    post.place() === post.place(), // wrong
    frame.posts.includes(post), // wrong
    frame.posts.filter((one) => one === post), // wrong
    lengths.sort(), // wrong
    new Set(lengths), // wrong
    a && b, // wrong
    !a, // wrong
    -a, // wrong
    post < post, // wrong
    post.place() <= post.place(), // wrong
    frame.posts >= frame.posts, // wrong
    Object.is(a, b), // wrong
    posts.has(post), // wrong
    frame.posts.findLast((one) => one.place()), // wrong
    frame.posts.filter((one) => {
      return one.place(); // wrong
    }),
    names.has("P"),
    [Net, Slide].map((kind) => kind === Net),
    a.equals(b),
    a < b,
    frame.posts.some((one) => one.equals(post)),
    frame.corner === null,
    frame.ageGroup === post.ageGroup,
    frame.posts.map((one) => one.place()),
    lengths.sort((one, other) => one.base - other.base),
    frame.corner ? mm(1) : mm(2),
  ];
}
