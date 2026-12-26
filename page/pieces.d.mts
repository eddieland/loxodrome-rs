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
  edition: string;
  schema: string;
}
export interface Job {
  ordinal: number;
  rule: number;
  first: string;
  need: string[];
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
type RecordList = Record<string, unknown>[];
interface Said {
  findings: RecordList;
  gaps: RecordList;
  not_in_data: Record<string, number>;
}
export interface Answer {
  ordinal: number;
  rule: number;
  first: string;
  status: "findings" | "passed" | "no_verdict";
  reason: string | null;
  missing: string[];
  stopped: string | null;
  said: Said | null;
}
export interface Receipt {
  run: string;
  owner: [number, number];
  have: Record<string, string>;
  answers: Answer[];
}
type Batch = Said & { stopped: RecordList };
export class Pieces {
  constructor(core: object, layout: string, modules: Uint8Array[], options?: {
    profile?: string;
    files?: Record<string, string>;
    times?: Record<string, number>;
  });
  readonly inputs: Inputs[];
  cut(rows: string, cuts: [number[], number[]], maxRows?: number): { plan: Plan; rows: string[][] };
  work(piece: Manifest, rows: string[]): Receipt;
  join(plan: Plan, replies: Receipt[]): {
    jobs: Answer[];
    report: Batch & { tried: Batch; problems: RecordList; notes: RecordList };
  };
  close(): void;
}
