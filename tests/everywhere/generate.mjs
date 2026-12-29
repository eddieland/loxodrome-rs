// A program is independent of the maps it will see. Cycle the hard cases so
// even a short run crosses both sides of the guard and comparison choices.
const families = [
  "count", "guard", "near", "units", "links", "emit",
  "pair", "count", "guard", "units", "overflow", "stop",
];

function stream(seed) {
  let state = Math.imul(seed ^ 0x9e3779b9, 0x85ebca6b);
  const below = n => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return Math.floor(state / 2 ** 32 * n);
  };
  const shuffle = list => {
    for (let i = list.length - 1; i > 0; --i) {
      const j = below(i + 1);
      [list[i], list[j]] = [list[j], list[i]];
    }
    return list;
  };
  return { below, shuffle, pick: (...items) => items[below(items.length)] };
}

export function generate(seed) {
  const { below, pick } = stream(seed);
  const slot = seed % families.length;
  // Alternate two repeated slots without losing either guard or division.
  const cycle = seed % (2 * families.length);
  const family = cycle === 12 ? "sum" : cycle === 20 ? "precision" : families[slot];
  const steps = [];
  const r = { seed, family, limit: 1, steps };
  if (family === "count" || family === "links") {
    r.start = below(9) - 4;
    r.limit = below(13) - 6;
    if (family === "count") {
      // Include negative non-multiples and both sides of the early exit.
      r.start = -5 - below(5);
      steps.push({ op: slot === 0 ? "floor" : "mod", k: 2 + below(4) }, { op: "loop", k: 1 + below(3) });
    }
    for (let i = 0, size = below(4); i < size; ++i) {
      const op = pick("+", "-", "*", "mod", "floor");
      steps.push({ op, k: ["mod", "floor"].includes(op) ? 2 + below(5) : below(11) - 5 });
    }
  } else if (["near", "emit", "stop"].includes(family)) {
    // A different reading at each rank makes a swapped tie visible even
    // after the report sorts by key. Keep the rank strictly increasing.
    r.start = below(5);
    r.limit = r.start + below(4);
    for (let i = 0, size = below(3); i < size; ++i) steps.push({ op: pick("+", "*"), k: 2 + below(2) });
  } else if (family === "guard" || family === "pair") {
    if (family === "guard") r.either = slot === 8;
    // Preserve distinct answers on the two paths and sometimes put one
    // exactly on the limit. Both branches can feed the following arithmetic.
    const shift = below(17) - 8;
    r.limit += shift;
    if (shift) steps.push({ op: "+", k: shift });
    if (below(2)) steps.push({ op: "*", k: 2 + below(5) });
  } else if (family === "units") {
    r.limit = 100 + below(901);
    r.exact = slot === 3;
    r.offset = 1 + below(50);
    r.factor = pick(4, 8);
  } else if (family === "sum") {
    r.limit = below(3);
  } else if (family === "precision") {
    r.fromPosts = true;
    r.factor = 2 ** 52;
  } else if (family === "overflow") {
    // One, two and three posts put the product at 0, 2^62 and 2^63.
    r.factor = 2147483648;
  }
  return r;
}

export function park(r, mapSeed) {
  const { below, pick, shuffle } = stream(mapSeed ^ Math.imul(r.seed, 0x27d4eb2d));
  const { family } = r;
  const x = below(1000000) - 500000;
  const point = (dx, dy = 0) => [x + dx, dy];
  const slide = [], post = [], chute = [], pit = [];
  const unit = mapSeed % 2 ? "m" : "mm";
  const rows = { crs: "OGC:CRS84", units: { pit: { depth: unit } }, slide, post, net: [], chute, pit };
  const frame = (id, posts, dx = below(10000), y = 0) =>
    slide.push({ id, geometry: [point(dx, y), point(dx, y + 9000 + below(4000))], posts });
  const pole = (id, age_group, dx = below(10000)) => post.push({ id, age_group, geometry: point(dx) });
  if (family === "units" || family === "guard") {
    // No two chutes share a target. A speculative read past a short circuit
    // can add a dependency even if it never changes a verdict.
    const ride = (id, is_wet, depth, target = "pit-" + id) => {
      const into = target ?? undefined;
      const dx = chute.length * 30000;
      chute.push({ id, is_wet, into, geometry: [[...point(dx), 0], [...point(dx + 8000), 0]] });
      if (into && into !== "lost") {
        pit.push({ id: into, depth: typeof depth === "number" && unit === "m" ? depth / 1000 : depth,
          geometry: { shell: [point(dx, 0), point(dx + 8000, 0), point(dx, 7000)] } });
      }
    };
    const active = !r.either;
    ride("bare", active, null);
    ride("unknown", active, undefined);
    ride("unlinked", active, undefined, null);
    ride("dangling", active, undefined, "lost");
    if (family === "guard") {
      ride("known", active, 10 + below(1000));
      ride("skip", !active, undefined);
      ride("skipKnown", !active, r.either ? null : 100);
      ride("flag", undefined, null);
      ride("extra", pick(false, true), pick(undefined, null, 700));
    } else {
      const at = r.limit * r.factor - r.offset;
      ride("equal", false, at);
      ride("above", true, at + 1);
      ride("below", false, at - 1);
      ride("half", true, at + r.factor / 2);
      // A binary fraction of a millimetre with a half-micrometre tie.
      ride("extra", false, at + below(9) + (unit === "mm" ? 0.0625 : 0));
    }
  } else if (family === "near") {
    // All posts are within 1 m, on the equator. Two occupy the same
    // position, at a distance strictly between the other two distances.
    const dx = 2000 + below(1000);
    pole("Z", null, dx);
    pole("A@/#%", null, dx);
    pole("P", null, 800 + below(200));
    pole("B", null, -4000 - below(1000));
    frame("west", ["P"], 0);
    frame("east", ["B"], 3300 + below(500));
  } else if (family === "pair" && mapSeed >= 6) {
    // First a sole post with unknown age, then two judgements on that
    // post beside an explicit null. Keep both occurrences of the same gap.
    pole("P", undefined);
    if (mapSeed === 7) pole("Q", null);
    frame("S", mapSeed === 6 ? ["P"] : ["P", "P", "Q"]);
  } else if (family === "sum" || family === "precision") {
    pole("P", null);
    frame("one", ["P"]);
    // The length of this list puts the intermediate product exactly at 2^53.
    if (family === "precision") frame("two", ["P", "P"]);
    else frame("more", Array(2 + below(3)).fill("P"));
    if (mapSeed === 6) frame("empty", []);
    if (mapSeed === 7) frame("broken", ["lost", "P"]);
  } else {
    const keys = ["P", "Q", "R", "T"];
    pole("P", null);
    pole("Q", "all");
    pole("R", "toddlers");
    pole("T", undefined);
    if (family === "overflow") {
      frame("low", ["P"]);
      frame("high", ["Q", "R"]);
      if (mapSeed % 2) frame("over", ["R", "P", "Q"]);
    } else if (family === "stop") {
      frame("first", ["Q", "R"]);
      frame("last", ["P", "Q", mapSeed % 2 ? "P" : "R"]);
    } else {
      frame("unlinked", undefined);
      frame("extra", shuffle(keys.slice()).slice(0, 1 + below(4)));
      if (family === "count") {
        for (let i = 1; i <= 4; ++i) {
          frame("s" + i, shuffle(keys.slice()).slice(0, i), undefined, i === 1 ? 1000 : 0);
        }
      } else {
        frame("all", ["R", "Q"]);
        frame("early", ["P", "T"]);
        frame("late", ["Q", "T"]);
        frame("mixed", ["R", "P", "Q"]);
        if (family === "pair") {
          frame("repeat", ["P", "lost", "P"]);
          if (mapSeed === 5) frame("empty", []);
        }
      }
    }
  }
  for (const table of [slide, post, chute, pit]) shuffle(table);
  return JSON.parse(JSON.stringify(rows));
}

// Every change decreases the syntax tree or its constants. Do not change
// the comparison to a different family while isolating the first difference.
export function* simpler(r) {
  for (const [i, step] of r.steps.entries()) {
    yield { ...r, steps: r.steps.toSpliced(i, 1) };
    const k = ["mod", "floor"].includes(step.op) ? 2 : 0;
    if (step.k !== k) yield { ...r, steps: r.steps.with(i, { ...step, k }) };
  }
  for (const name of ["limit", "offset", "start"]) {
    if (r[name]) yield { ...r, [name]: 0 };
  }
  if (r.factor > 1) yield { ...r, factor: 1 };
  if (r.exact) yield { ...r, exact: false };
}
