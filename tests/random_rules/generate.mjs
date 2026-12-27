// One seed owns one program and its input. Draw syntax, not just constants in a fixed rule.
export function generate(seed) {
  let state = Math.imul(seed ^ 0x9e3779b9, 0x85ebca6b);
  const below = n => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return Math.floor(state / 2 ** 32 * n);
  };
  const pick = (...choices) => choices[below(choices.length)];
  const number = () => below(13) - 6;
  const family = [
    "count", "height", "count", "near", "count", "link", "count", "halves",
    "count", "links", "count", "height", "count", "division", "count", "link",
    "count", "height", "count", "near", "count", "count", "key", "remainder",
  ][seed % 24];
  // Every node takes and returns an integer. Positive divisors make div_euclid
  // floor division. Odd divisors keep round away from ties in shared programs.
  function expression(depth) {
    if (!depth) return "v";
    const op = pick("+", "-", "*", "floor", "mod", "round", "abs", "min", "max", "helper");
    const k = ["floor", "mod"].includes(op) ? 2 + below(5) : op === "round" ? pick(3, 5, 7) : number();
    return { op, k, inner: expression(depth - 1) };
  }
  const steps = [];
  if (family === "count" || family === "links") {
    for (let i = 0, size = 1 + below(4); i < size; i++) {
      const op = pick("put", "branch", "pairs", "loop", "filter", "swap", "lookup", "while", "sort", "fraction");
      steps.push({ op, test: 1 + below(3), expr: expression(1 + below(3)), k: number() });
    }
  }
  const rule = {
    seed, family, steps, start: number(), factor: pick(2, 3, 4), offset: 1 + below(250),
    guard: pick("nothing", "gap", "none"), end: pick("start", "end"),
    radius: 2 + below(3), extra: pick(true, false), threshold: number(),
    vertex: family === "height" && pick(true, false),
  };
  const x = below(1000000) - 500000, y = below(1000000) - 500000;
  const point = (dx, dy) => [x + dx, y + dy];
  const park = { crs: "OGC:CRS84", units: { pit: { depth: "mm" } }, post: [], net: [], slide: [], chute: [], pit: [] };
  if (family === "height") {
    // Linked depth is known, explicitly absent, or omitted. Heights and flags
    // independently go missing, after both sides of the wet/dry branch.
    for (const [i, depth] of [rule.offset, null, undefined].entries()) {
      const dx = i * 30000;
      park.pit.push({ id: `pit${i}`, depth, geometry: { shell: [point(dx, 0), point(dx + 8000, 0), point(dx, 7000)] } });
    }
    const ride = (id, into, is_wet, z) => {
      const dx = (park.chute.length - 2) * 30000;
      park.chute.push({ id, into, is_wet, geometry: [
        [...point(dx, 0), z], [...point(dx + 8000 + below(4000), 0), z === null ? null : below(500)],
      ] });
    };
    ride("dry", "pit0", false, below(500));
    ride("wet", "pit0", true, below(500));
    ride("bare", "pit1", true, 10);
    ride("unknown", "pit2", false, 200);
    ride("lost", "elsewhere", true, 300);
    ride("unsurveyed", "pit0", false, null);
    ride("flag", "pit0", undefined, 100);
  } else {
    const post = (id, dx, age_group) => park.post.push({ id, geometry: point(dx, 0), age_group });
    const slide = (id, dx, dy, posts, age_group) => park.slide.push({
      id, geometry: [point(dx - 7000, dy), point(dx + 5000 + below(5000), dy)], posts, age_group,
    });
    post("P@/%", -1, null);
    post("Q", 80000, "toddlers");
    post("R", 160000, "all");
    post("T", 240000, undefined);
    if (family === "near") {
      // A hit, two other targets across the cut, and a gap after a first emit.
      slide("mine", 0, -2000, ["P@/%"], null);
      slide("A", 0, 3000 + below(2000), ["Q"], null);
      slide("B@", 0, 9000 + below(2000), ["Q"], null);
      slide("first", 80000, 1000, ["R"], null);
      slide("missing", 80000, 5000, undefined, null);
    } else {
      // The branch tests and loop bounds only depend on n. Each survives
      // the optional early return. Four links exercise both arms of i < test.
      const ids = park.post.map(p => p.id);
      for (let n = 1; n <= 4; n++) slide(`s${n}`, (n - 2) * 20000, n * 4000, ids.slice(0, n), "all");
      slide("null", 50000, -1000, ["Q"], null);
      slide("unknown", 70000, -2000, ["R"], undefined);
      slide("unlinked", 90000, -3000, undefined, "all");
      if (family === "links") {
        slide("late", 110000, 9000, ["Q", "T"], "all");
        // Every arm of a later numeric step needs a four-link witness even
        // when an eager read of T leaves a gap on s4.
        slide("four", -30000, -3000, ["Q", "P@/%", "R", "Q"], "all");
      }
    }
  }
  // Match the JSON seen by all three readers, including omitted fields.
  return { ...rule, park: JSON.parse(JSON.stringify(park)), cuts: [[x, x + 75000], [y]] };
}

// Delete whole statements, peel expression nodes and simplify constants.
// Each candidate remains a well-scoped rule, with the same input and guards.
export function* simpler(rule) {
  for (const [i, step] of rule.steps.entries()) {
    yield { ...rule, steps: rule.steps.filter((_, j) => i !== j) };
    const replace = change => ({ ...rule, steps: rule.steps.with(i, { ...step, ...change }) });
    if (step.op !== "put") yield replace({ op: "put" });
    for (const expr of smaller(step.expr)) yield replace({ expr });
    if (step.k && ["branch", "pairs", "fraction", "sort", "lookup"].includes(step.op)) yield replace({ k: 0 });
  }
  if (["height", "count"].includes(rule.family) && rule.guard !== "none") yield { ...rule, guard: "none" };
  if (["count", "links"].includes(rule.family) && rule.start) yield { ...rule, start: 0 };
  if (["height", "near", "link", "links"].includes(rule.family) && rule.extra) yield { ...rule, extra: false };
  if (rule.vertex) yield { ...rule, vertex: false };
  if (["height", "near", "link", "links"].includes(rule.family) && rule.offset) yield { ...rule, offset: 0 };
}

function* smaller(expr) {
  if (expr === "v") return;
  yield expr.inner;
  if (expr.k && ["+", "-", "*", "min", "max"].includes(expr.op)) yield { ...expr, k: 0 };
  for (const inner of smaller(expr.inner)) yield { ...expr, inner };
}
