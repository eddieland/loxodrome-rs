// The ordinary hosts check an example before judging a map. Calculate the
// finding at the low built-in limit before compiling any of the spellings.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

const mm = count => ({ count, unit: "mm", of: "Length" });

export function plan(rules) {
  const cases = rules.map(r => {
    const rows = { crs: "OGC:CRS84", units: { pit: { depth: "mm" } }, slide: [], post: [], chute: [], pit: [], net: [] };
    for (const { kind, id, values } of sketch(r, 9000, n => n)) rows[kind].push({ id, ...values });
    return [r, rows, true];
  });
  const answers = JSON.parse(execFileSync(".venv/bin/python", ["-I", "tests/everywhere/reference.py"], {
    input: JSON.stringify(cases),
  }));
  const examples = new Map(rules.map((r, i) => {
    // This fixed regression stops on every slide in compiled TypeScript.
    if (r.family === "precision" && !r.fromPosts) return [r, []];
    const { findings } = answers[i][1];
    assert.equal(findings.length, 1);
    const [{ key, measured, unit }] = findings;
    const value = unit === "mm" ? mm(measured) : measured;
    const expect = [{ on: key.slice("park.check/".length), value, at: [0, 0] }];
    return [r, [{ name: "One reading", things: sketch(r, 1, mm), expect }]];
  }));
  return r => examples.get(r);
}

// Maps use nanodegrees and drawings use metres. The only search has one
// candidate exactly at the origin, independent of scale and rotation.
function sketch(r, step, length) {
  if (r.family === "units" || r.family === "guard") {
    const depth = r.family === "units" ? length(100 * r.factor - r.offset) : null;
    return [
      { kind: "chute", id: "C", values: { geometry: [[0, 0, length(0)], [step, 0, length(0)]], into: "D", is_wet: true } },
      { kind: "pit", id: "D", values: { geometry: { shell: [[0, 0], [step, 0], [0, step]] }, depth } },
    ];
  }
  return [
    { kind: "slide", id: "S", values: { geometry: [[0, 0], [step, 0]], posts: ["P"] } },
    { kind: "post", id: "P", values: { geometry: [0, 0], age_group: null } },
  ];
}
