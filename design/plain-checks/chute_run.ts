// A sketch with stand-in types. TypeScript cannot give `<=` a meaning, so it has the words only.
declare class Length {
  private readonly length: true;
  count(unit: "mm" | "m"): number;
}
declare class Place {
  private readonly place: true;
}
declare class Answer {
  private readonly answer: true;
}
declare class Comparison {
  private readonly comparison: true;
}
declare class AtMost<T> {
  private readonly most: T;
}
declare class AtLeast<T> {
  private readonly least: T;
}
declare class Setting<T> {
  private readonly setting: T;
}
type Compared = { exact: true } | { roundTo: Length };
type About<T> = { range?: [T, T]; why: string };
type Seen<L> = { [K in keyof L]: L[K] extends Setting<infer T> ? T : L[K] };

declare const limits: {
  atMost(value: Length, about: Compared & About<Length>): AtMost<Length>;
  atMost(value: number, about: About<number>): AtMost<number>;
  atLeast(value: Length, about: Compared & About<Length>): AtLeast<Length>;
  setting(value: Length, about: About<Length>): Setting<Length>;
};
declare function mm(count: number): Length;
declare function atMost<T>(reading: T, limit: AtMost<T>): Comparison;
declare function atLeast<T>(reading: T, limit: AtLeast<T>): Comparison;
declare function check(first: Comparison, ...others: Comparison[]): Answer;
declare function skip(why: string): Answer;
declare class Chute {
  length(): Length;
  start(): Place;
  end(): Place;
}
declare function heightAt(line: Chute, place: Place): Length;
declare function rule<L>(declared: {
  id: string;
  version: number;
  severity: "error" | "warning" | "info";
  exceptions?: object[];
  each: typeof Chute;
  limits: L;
  judge(chute: Chute, numbers: Seen<L>): Answer;
}): unknown;

/** Both ends of a ride must be low enough. */
export default rule({
  id: "chute.run",
  version: 1,
  severity: "error",
  exceptions: [{ anyOf: [{ staffed: true }, { hasRail: true }], limits: { max_end_mm: mm(450) } }],
  each: Chute,
  limits: {
    max_start_mm: limits.atMost(mm(2000), { roundTo: mm(1), range: [mm(1500), mm(2500)], why: "Height of the platform" }),
    max_end_mm: limits.atMost(mm(300), { roundTo: mm(1), range: [mm(100), mm(500)], why: "One step down" }),
    min_run_mm: limits.setting(mm(1000), { range: [mm(500), mm(1500)], why: "Exclude short steps" }),
  },

  judge(chute, { max_start_mm, max_end_mm, min_run_mm }) {
    const ride = chute.length();
    if (mm(Math.round(ride.count("mm"))) < min_run_mm) return skip("short ride");
    const end = heightAt(chute, chute.end());
    const start = heightAt(chute, chute.start());
    return check(atMost(start, max_start_mm), atMost(end, max_end_mm));
  },
});

// tsc must report each of these. An unused expectation is an error too.
export function mistakes(reading: Length, limit: AtMost<Length>): void {
  // @ts-expect-error a sign
  check(reading <= limit);
  // @ts-expect-error the wrong word
  atLeast(reading, limit);
  // @ts-expect-error a count against a length
  atMost(3, limit);
  // @ts-expect-error nothing on how it compares
  limits.atMost(mm(1), { why: "One step down" });
  // @ts-expect-error a bare number for a length
  limits.atMost(1500, { exact: true, why: "One step down" });
}
