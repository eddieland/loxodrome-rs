// What Python says about a map, and whether somebody else says the same. For the tests of the page.

import { execFileSync } from "node:child_process";

const sorted = (one) =>
  one && typeof one === "object" && !Array.isArray(one)
    ? Object.fromEntries(Object.keys(one).sort().map((key) => [key, sorted(one[key])]))
    : Array.isArray(one) ? one.map(sorted) : one;

export const same = (one, other) => JSON.stringify(sorted(one)) === JSON.stringify(sorted(other));

export const python = (...files) =>
  JSON.parse(execFileSync(".venv/bin/python", ["-m", "example.judge", ...files], { encoding: "utf8" }));
