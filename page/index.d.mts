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
  at: Place;
  measured: number;
  unit: string;
  severity: "info" | "warning" | "error";
  limit: { name: string; value: number; where: Record<string, unknown> };
  shown: Record<string, Place>;
}
export interface Gap extends Result {
  /** @deprecated Use subjects[0]. Kept for one release. */
  subject: string;
  /** Missing rows when a checked piece could not answer. */
  missing?: string[];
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
  problems: Array<{ code: string; key: string; at: Place | null; found: unknown; expected: string } & (
    | { fatal?: false; kind: string; id: string | null; row: number; property: string; text: string }
    | { fatal: true; kind: string | null; id: null; property: string | null; text: string }
  )>;
  notes: { rule: string; text: string }[];
}
/** JSON texts from lox layout and a map, then the bytes of trusted compiled modules. */
export function judge(
  layout: string,
  rows: string,
  modules: readonly Bytes[],
  options?: { profile?: string; engine?: Bytes }
): Promise<Report>;
