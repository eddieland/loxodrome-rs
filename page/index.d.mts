export type Bytes = ArrayBuffer | Uint8Array;
/** A map header. Shell positions are [longitude, latitude] in nanodegrees. */
export interface Covers {
  shell: [number, number][];
  kinds?: Record<string, { shell: [number, number][] } | "world">;
  /** Maximum distance from a source to a target by forward property, in meters. */
  incoming_m?: Record<string, number>;
}
export interface Place {
  lat_ndeg: number;
  lon_ndeg: number;
}
export interface Result {
  key: string;
  rule: string;
  subjects: string[];
}
interface CommonFinding extends Result {
  version: number;
  at: Place | null;
  /** No kind in the finding key has geometry. A null pin alone does not imply this. */
  no_place?: true;
  /** Vertices of the pin's joined line, or the first joined witness by label for no_place. */
  constructed?: Place[];
  /** One-based source row for a schema finding. */
  row?: number;
  kind?: string;
  property?: string;
  found?: unknown;
  expected?: string;
  detail?: string;
  severity: "info" | "warning" | "error";
  shown: Record<string, Place>;
}
export interface NumericFinding extends CommonFinding {
  reason?: never;
  measured: number;
  bound?: "lower" | "upper";
  unit: string;
  limit: { name: string; value: number; comparison?: "exact" | "rounded" | "count"; round_to?: number; break_at?: boolean; upper?: { name: string; value: number; where: Record<string, string | null> }; where: Record<string, string | null>; certain: boolean; alternatives: string[] };
}
export interface DecisionFinding extends CommonFinding {
  reason: string;
  measured?: never;
  bound?: never;
  unit?: never;
  limit?: never;
}
export type Finding = NumericFinding | DecisionFinding;
export interface Gap extends Result {
  code: string;
  /** Named witnesses when a missing optional drawing prevented the default pin. */
  shown?: Record<string, Place>;
  constructed?: Place[];
  /** Missing rows when a checked piece could not answer. */
  missing?: string[];
  cause?: string;
  reason: string;
  about: string | null;
}
export interface Results {
  findings: Finding[];
  gaps: Gap[];
  /** One key per passing comparison, with repeats, when recordPasses is enabled. */
  passed?: string[];
  skipped?: (Result & { reason: string })[];
  pass_readings?: { key: string; readings: {
    name: string; measured: number; unit: string; comparison: "exact" | "rounded" | "count"; round_to?: number;
    sense: "at_most" | "at_least" | "below" | "above" | "band"; bound?: "lower" | "upper";
    limits: { value: number; upper?: number }[];
  }[] }[];
  not_in_data: Record<string, number>;
  not_in_data_code?: string;
  stopped: { rule: string | null; why: string; code: string }[];
}
export interface Report extends Results {
  /** One entry per loaded rule id, including trial rules. */
  builds: Record<string, { version: number; module: string; source?: string }>;
  tried: Results;
  /** Absent starting tables, each with the sorted ids of the rules that start there. */
  missing_tables?: Record<string, string[]>;
  problems: Array<{ fatal: true; code: string; key: string; at: Place | null; found: unknown; expected: string;
    kind: string | null; id: null; property: string | null; text: string }>;
  notes: { rule: string; text: string }[];
}
/** JSON texts from lox layout and a map, then the bytes of trusted compiled modules. */
export function judge(
  layout: string,
  rows: string,
  modules: readonly Bytes[],
  options?: { profile?: string; engine?: Bytes; recordPasses?: boolean; recordSkips?: boolean }
): Promise<Report>;
