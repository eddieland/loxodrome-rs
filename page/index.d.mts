export type Bytes = ArrayBuffer | Uint8Array;
export interface Place {
  lat_ndeg: number;
  lon_ndeg: number;
}
export interface Result {
  key: string;
  rule: string;
  subjects: string[];
}
export interface Finding extends Result {
  version: number;
  at: Place | null;
  property?: string;
  detail?: string;
  measured: number;
  bound?: "lower" | "upper";
  unit: string;
  severity: "info" | "warning" | "error";
  limit: { name: string; value: number; break_at?: boolean; upper?: { name: string; value: number; where: Record<string, string | null> }; where: Record<string, string | null>; certain: boolean; alternatives: string[] };
  shown: Record<string, Place>;
}
export interface Gap extends Result {
  /** Missing rows when a checked piece could not answer. */
  missing?: string[];
  cause?: string;
  reason: string;
  about: string | null;
}
export interface Results {
  findings: Finding[];
  gaps: Gap[];
  not_in_data: Record<string, number>;
  stopped: { rule: string | null; why: string }[];
}
export interface Report extends Results {
  tried: Results;
  problems: Array<{ fatal: true; code: string; key: string; at: Place | null; found: unknown; expected: string;
    kind: string | null; id: null; property: string | null; text: string }>;
  notes: { rule: string; text: string }[];
}
/** JSON texts from lox layout and a map, then the bytes of trusted compiled modules. */
export function judge(
  layout: string,
  rows: string,
  modules: readonly Bytes[],
  options?: { profile?: string; engine?: Bytes }
): Promise<Report>;
