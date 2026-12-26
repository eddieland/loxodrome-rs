export type Bytes = ArrayBuffer | Uint8Array;
export interface Place {
  lat_ndeg: number;
  lon_ndeg: number;
}
export interface Finding {
  key: string;
  rule: string;
  version: number;
  subjects: string[];
  at: Place;
  measured: number;
  unit: string;
  severity: "info" | "warning" | "error";
  limit: { name: string; value: number; where: Record<string, unknown> };
  shown: Record<string, Place>;
}
export interface Gap {
  rule: string;
  subject: string;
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
  problems: { id: string; text: string }[];
  notes: { rule: string; text: string }[];
}
/** JSON texts from lox layout and a map, then the bytes of trusted compiled modules. */
export function judge(
  layout: string,
  rows: string,
  modules: readonly Bytes[],
  options?: { profile?: string; engine?: Bytes }
): Promise<Report>;
