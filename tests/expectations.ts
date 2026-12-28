// Let TypeScript infer the array element type from the first finding.
import { example, fails, mm, noVerdict } from "loxodrome/rules";

export const checks = [fails("A", 4, [0, 0])].concat(noVerdict("B", "missing_value"));
export const counts = example("Count and gap", [], ...checks);

const distances = [fails("A", mm(1500.3), [0, 0])];
distances.push(noVerdict("B", "missing_value"));
distances.push(fails("C", mm(1500.4), [0, 0]).within(mm(0.2)));
export const lengths = example("Lengths and gap", [], ...distances);
