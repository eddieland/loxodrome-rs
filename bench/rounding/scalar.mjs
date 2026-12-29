import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

for (const row of readFileSync(0, "utf8").trim().split("\n")) {
  const words = row.split(" ");
  const [raw, low, high, dir, strict, bound, step, slack, error] = words.map(Number);
  const x = step ? Math.sign(raw) * Math.round(Math.abs(raw / step)) * step : raw;
  const a = bound < 0 ? -Infinity : x - error;
  const b = bound > 0 ? Infinity : x + error;
  let answer;
  if (low !== high) {
    answer = a > low + slack && b < high - slack ? "F" :
      b <= low + slack || a >= high - slack ? "P" : "G";
  } else {
    const fails = (t) => strict ? (t-low)*dir >= slack : (t-low)*dir > slack;
    answer = fails(a) !== fails(b) ? "G" : fails(a) ? "F" : "P";
  }
  const buf = Buffer.alloc(8);
  buf.writeDoubleBE(x + 0);
  assert.deepEqual([answer, buf.toString("hex")], words.slice(9), row);
}
