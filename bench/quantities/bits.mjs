// Compare every returned bit, including the sign of zero. A gap has no value.
import { readFileSync } from "node:fs";
import { grade, nearest } from "../../target/quantities/js/scalar.js";

const { instance } = await WebAssembly.instantiate(readFileSync("target/quantities/typed.wasm"));
const bits = new DataView(new ArrayBuffer(8));
function hex(x) {
  if (Number.isNaN(x)) return "gap";
  bits.setFloat64(0, x);
  return bits.getBigUint64(0).toString(16).padStart(16, "0");
}
const rows = JSON.parse(readFileSync(0, "utf8"));
for (const [a, b, expected] of rows) {
  for (const api of [{ grade, nearest }, instance.exports]) {
    const value = api.grade(a, b);
    const seen = [hex(value), hex(Number.isNaN(value) ? value : api.nearest(value))];
    if (String(seen) !== String(expected)) throw Error(JSON.stringify({ a, b, expected, seen }));
  }
}
console.log(rows.length, "pairs agree in Python, native Rust, TS and Wasm");
