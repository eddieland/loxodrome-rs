// The constructors that 0.1.1 had round a recorded number to whole base units
// in a rule of its style. Each is held to that in three languages, just beside
// the step to which it rounds and on both sides of an exact limit of 5.
const constructors = [
  ["mm", ["mm(", ")"], 1e3, 1], ["meters", ["meters(", ")"], 1e6, 1000],
  ["Length", ["Length(", ', "um")'], 1], ["Length", ["Length(", ', "cm")'], 1e4], ["Length", ["Length(", ', "km")'], 1e9],
  ["Length", ["Length(", ', "in")'], 25_400], ["Length", ["Length(", ', "ft")'], 304_800],
  ["Weight", ["Weight(", ', "g")'], 1], ["Weight", ["Weight(", ', "kg")'], 1e3],
];

export const RAMP = `
[kind.Ramp]
about = "An invented ramp in a park."

[kind.Ramp.geometry]
holds = "line"
required = true
about = "From the foot to the top."

[kind.Ramp.size]
holds = "number"
about = "A recorded number, in the unit that a rule gives it."
`;

const parts = [0.4, 0.499, 0.5, 0.501, 0.6];

/** `gap`: how many of the limit's millimetres are 5. Without it the rule compares by itself. */
export const recorded = constructors.flatMap(([name, call, factor, gap], i) => [undefined, gap].slice(0, gap ? 2 : 1).map(gap => ({
  seed: `_recorded${i}${gap ? "gap" : ""}`, family: "recorded", name, call, factor, gap, steps: [], end: "start",
  threshold: gap ? 5 * gap : 0, cuts: [[25000], []],
  park: { crs: "OGC:CRS84", ramp: [5, ...parts.flatMap(part => [5 - part / factor, 5 + part / factor]), 0.29, 1.001, undefined]
    .map((size, i) => ({ id: `R${i}`, geometry: [[i * 5000, 0], [i * 5000 + 1000, 0]], ...(size === undefined ? {} : { size }) })) },
})));

/** On which side of the limit this recorded number is once it is rounded, halves away from zero. */
export const side = (size, factor) => Math.sign(Math.round(size * factor) - 5 * factor);
export const sizes = r => new Map(r.park.ramp.map(({ id, size }) => [id, size]));
