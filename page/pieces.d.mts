import type { Report, Results } from "./index.mjs";

/** Load page/pieces.wasm with loadCore. A snapshot is ordinary map JSON text. */
export interface Inputs {
  id: string;
  version: number;
  kinds: number[];
  each: number | null;
  links: number[];
  limits_by: string[];
  reach_um: number | null;
  trial: boolean;
  record_passes?: boolean;
  edition: string;
  schema: string;
}
/** First ids mapped to zero-based longitude and latitude cell indices. */
export type Owners = Record<string, [number, number]>;
export interface Job {
  ordinal: number;
  rule: number;
  first: string;
  ends?: string[];
  need: string[];
  absent?: string[];
  blocked: { reason: string; missing: string[] } | null;
}
export interface Manifest {
  run: string;
  owner: [number, number];
  expected: Record<string, string>;
  jobs: Job[];
}
export interface Plan {
  rules: Inputs[];
  pieces: Manifest[];
}
type Said = Pick<Results, "passed" | "skipped" | "pass_readings" | "findings" | "gaps" | "not_in_data">;
export interface Answer {
  ordinal: number;
  rule: number;
  first: string;
  status: "findings" | "passed" | "no_verdict";
  reason: string | null;
  code?: string;
  missing: string[];
  stopped: string | null;
  stop_code?: string;
  stop_check?: string;
  said: Said | null;
}
export interface Receipt {
  run: string;
  owner: [number, number];
  have: Record<string, string>;
  answers: Answer[];
}
export class Pieces {
  constructor(core: object, layout: string, modules: Uint8Array[], options?: {
    profile?: string;
    recordPasses?: boolean;
    recordSkips?: boolean;
    files?: Record<string, string>;
    times?: Record<string, number>;
  });
  readonly inputs: Inputs[];
  cut(rows: string, cuts: [number[], number[]], maxRows?: number, owners?: Owners): { plan: Plan; rows: string[][] };
  work(piece: Manifest, rows: string[]): Receipt;
  join(plan: Plan, replies: Receipt[]): {
    jobs: Answer[];
    report: Report;
  };
  close(): void;
}
