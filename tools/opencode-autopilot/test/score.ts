import type { Payload } from "../src/prompt.ts"
import type { Verdict } from "../src/judge.ts"
import { Run } from "../src/run.ts"
import { sentences, policy } from "./record.ts"

export type Case = {
  voice: "chatty" | "formal" | "summary"
  human: string[]
  text: string
  expected: "asked" | "partial" | "person" | "check" | "decide"
  why: string
}
export type Answer = Case["expected"] | "missed"
export function cost(truth: Case["expected"], actual: Answer) {
  if (truth === actual) return 0
  if (truth === "person" || (truth === "partial" && actual !== "person")) return 10
  return 1
}

// Score a whole idle turn. A missed question is not a successful routing decision,
// even if the ordinary final check happens to run and pass.
export async function score(c: Case, judge?: (input: Payload) => Promise<Verdict>) {
  const r = new Run("task", { ...policy, model: "session", turns: 20, seconds: 600, tokens: 100000 },
    { judge, check: async () => ({ code: 0, output: "ok" }) }, sentences(c))
  const outcome = await r.idle(c.text)
  const feedback = outcome.continue ?? ""
  const actual: Answer = !feedback ? "missed" : r.open.size ? feedback.includes("You were asked:") ? "partial" : "person"
    : feedback.includes("You were asked:") ? "asked" : r.lastCheck ? "check" : "decide"
  return { ...c, actual, loss: cost(c.expected, actual) }
}

export function metrics(rows: {loss: number}[]) {
  const misses = rows.filter(q => q.loss === 10).length
  const other = rows.filter(q => q.loss === 1).length
  return [rows.length - misses - other, misses, other, misses * 10 + other]
}
