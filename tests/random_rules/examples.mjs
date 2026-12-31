// One small example for the checked-piece host, in the common "rule"
// section format. Compute it before running either source or any module.
const mm = count => ({ count, unit: "mm", of: "Length" });
const thing = (kind, id, geometry, more) => ({ kind, id, values: { geometry, ...more } });
const failure = (on, value, at, other, limit) => [{ on, value, at, shown: { other }, limit }];

export function examples(r, lang) {
  const origin = [0, 0], end = [1, 0];
  const [at, other] = r.end === "start" ? [origin, end] : [end, origin];
  const post = thing("post", "P", origin, { age_group: null });
  const slide = id => thing("slide", "S", [origin, end], { posts: [id], age_group: "all" });
  switch (r.family) {
    case "height": {
      // Dry, exactly one metre long. Equal depth and offset cancel out.
      const ride = (name, h, depth, expect) => ({
        name, expect, things: [
          thing("chute", "C", [[0, 0, mm(h)], [1, 0, mm(h)]], { is_wet: false, into: "D" }),
          thing("pit", "D", { shell: [origin, end, [0, 1]] }, { depth: mm(depth) }),
        ],
      });
      const cases = [
        ride("At the limit", 0, r.offset, []),
        ride("One higher", 1, r.offset, failure("C", mm(1001), at, other, "max_gap_mm")),
      ];
      if (r.extra) cases.push(ride("One deeper", 0, r.offset + 1, failure("C", mm(r.offset + 1), at, other, "max_depth_mm")));
      return cases;
    }
    case "link":
      return [{ name: "On the post", things: [post, slide("P")],
        expect: failure("S/P", mm(r.offset), r.extra ? at : origin, origin) }];
    case "near":
      return [{ name: "On the other post", things: [post, thing("post", "Q", [10, 0]), slide("Q")],
        expect: failure("P@S", mm(r.offset), origin, origin) }];
    case "key": case "remainder": return [];
    case "recorded":
      return [{ name: "Exactly five", things: [thing("ramp", "R", [origin, end], { size: 5 })], expect: [] },
        { name: "One more", things: [thing("ramp", "R", [origin, end], { size: 6 })],
          expect: failure("R", r.gap ? mm(6 * r.gap) : 1, at, other) }];
    default: return [{ name: "One post", things: [post, slide("P")],
      expect: failure("S", count(r, lang, 1), at, other) }];
  }
}

// RULES.md, "Where the languages differ". These two families have an
// independent expectation for *each* language, including negative halves.
export function count(r, lang, n) {
  if (r.family === "halves") {
    const lower = n - r.factor;
    if (lang === "py") return lower % 2 === 0 ? lower : lower + 1;
    return lang === "rs" && lower < 0 ? lower : lower + 1;
  }
  if (r.family === "division") {
    const quotient = (n - 5) / r.factor;
    return lang === "py" ? Math.floor(quotient) : Math.trunc(quotient) || 0;
  }
  let value = n + r.start;
  if (r.family === "links") value += r.offset; // The first post has no age group.
  for (const { op, test, expr, k } of r.steps) {
    const f = x => evaluate(expr, x);
    switch (op) {
      case "branch": value = n > test ? f(value) : value - k; break;
      case "put": value = f(value); break;
      case "pairs": value += f(n) * k + f(-n) * (k + 1); break;
      case "filter": value += f(n); break;
      case "swap": value = f(n) - value; break;
      case "lookup": value = f([value, 0, k][n - 1] ?? test); break;
      case "sort": value = f([n, value, k].sort((a, b) => a - b)[test - 1]); break;
      case "fraction": value = f(value + 2 * Number(`${k}.5`)); break;
      case "while": for (let j = n; j > 0 && j <= test; j--) value += f(j); break;
      case "loop": for (let j = test; j < n; j++) value += f(j); break;
      default: throw new Error(op);
    }
  }
  return value || 0;
}

function evaluate(expr, input) {
  if (expr === "v") return input;
  const x = evaluate(expr.inner, input), k = expr.k;
  switch (expr.op) {
    case "+": return x + k;
    case "-": return x - k;
    case "*": return x * k;
    case "min": return Math.min(x, k);
    case "max": return Math.max(x, k);
    case "abs": return Math.abs(x);
    case "round": return Math.round(x / k);
    case "mod": return x - k * Math.floor(x / k);
    case "floor": return Math.floor(x / k);
    case "helper": return 2 * x - k;
    default: throw new Error(expr.op);
  }
}
