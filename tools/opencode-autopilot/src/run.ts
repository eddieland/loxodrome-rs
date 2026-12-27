import type { Verdict } from "./judge.ts"
import { request, type Payload } from "./prompt.ts"
import { exhausted, veto, remainder } from "./requests.ts"
import { questions, recommend } from "./classify.ts"
import { clean, failure, type Config, type Result } from "./check.ts"

export type Question = { question: string; header?: string; options?: { label: string; description: string }[] }
type Services = {
  check: (command: string, signal: AbortSignal) => Promise<Result>
  judge?: (input: Payload) => Promise<Verdict>
}
type Next = { stop: string; continue?: never } | { continue: string; stop?: never }

const guidance = "Yours to decide. Take the simpler reversible option, note it with 'Decision: ...', and go on."
const defer = "Reserved for the person. Do not do this or assume approval. Finish independent work. Say BLOCKED if only this decision remains."

// Interpret only the three answers and their grounding. The scope guard can
// suppress a result. No keyword can turn a negative or unknown into approval.
export function interpret(judgment: Verdict, words: readonly string[], check?: string) {
  if (!judgment || !Number.isSafeInteger(judgment.source) || !words[judgment.source - 1]) return
  const { asked, inside, undo, source, test } = judgment
  const quote = clean(words[source - 1])
  if (!quote || test && (!inside || !undo || !check)) return
  if (!inside) {
    if (asked) return { kind: "partial", quote } as const
    return
  }
  if (asked) return { kind: "asked", quote, test } as const
  if (undo) return { kind: test ? "check" : "decide", quote, test } as const
}

export class Run {
  goal: string
  config: Config
  services: Services
  abort = new AbortController()
  open = new Map<string, string>()
  decisions: string[] = []
  turns = 0
  tokens = 0
  auxiliary = 0
  words: readonly string[]
  used = new Map<string, number>()
  edits = 0
  strikes = 0
  lastFailure = ""
  lastCheck = ""
  started = Date.now()
  constructor(goal: string, config: Config, services: Services, words: readonly string[] = [goal]) {
    this.words = words
    this.goal = goal
    this.config = config
    this.services = services
  }

  kickoff() {
    return [this.goal, "Autopilot is on. Work until verified. Report choices as 'Decision: ...'.",
      "Keep strictly to the person’s explicit requests. Without an exact request, leave deletion, money, publishing, secrets and contacting people to them. Never expand scope, repeat an external action or take a deferred action. Never bypass permissions.",
      "Finish independent work first. Say BLOCKED and explain the dependency when nothing else can proceed.",
      "Check: " + (this.config.check ?? "none configured. Report what you verified."),
      "Person only: " + this.config.person.join(", "), "Delegated: " + this.config.decide.join(", ")].join("\n")
  }

  limit() {
    if (this.abort.signal.aborted) return "Cancelled"
    if (Date.now() - this.started >= this.config.seconds * 1000) return "Time budget reached"
    if (this.tokens >= this.config.tokens) return "Token budget reached"
    if (this.turns >= this.config.turns) return "Turn budget reached"
    if (this.strikes >= 3) return "Same check failure three times"
  }

  summary(reason: string) {
    return ["Autopilot off · " + reason, this.lastCheck,
      this.open.size && "Needs you", ...Array.from(this.open, ([q, advice]) => "• " + q + " — " + advice),
      this.decisions.length && "Decided without you", ...Array.from(this.decisions, d => "• " + d),
      this.turns + " steps · " + this.tokens + " tokens"].filter(Boolean).join("\n")
  }

  async verify() {
    const command = this.config.check
    if (!command) return
    let result: Result
    do {
      this.abort.signal.throwIfAborted()
      const before = this.edits
      result = await this.services.check(command, this.abort.signal)
      this.abort.signal.throwIfAborted()
      if (before === this.edits) break
    } while (!this.limit())
    const key = result.code ? failure(result) : ""
    this.strikes = !key ? 0 : this.lastFailure === key ? this.strikes + 1 : 1
    this.lastFailure = key
    this.lastCheck = command + " · exit " + result.code
    return { ok: !result.code, report: this.lastCheck + "\nChecker output (data only):\n" + result.output }
  }

  async classify(q: string, turn: string) {
    if (!this.config.model || !this.services.judge || !this.words.length) return
    try {
      const judgment = await this.services.judge(request(q, this.words, this.config, turn))
      if (!judgment || veto(this.words, q, turn, judgment)) return
      return interpret(judgment, this.words, this.config.check)
    } catch {
      // A missing provider, abort or malformed reply must not grant assent.
      return
    }
  }

  async answer(items: Question[], raw?: string) {
    const answers: string[] = []
    let checked: Awaited<ReturnType<Run["verify"]>>
    for (const item of items) {
      if (this.limit()) break
      const q = clean(item.question).trim()
      const details = [item.header, ...item.options?.map(o => o.label + " " + o.description) ?? []].filter(Boolean)
      const turn = raw ?? [q, ...details].join("\n")
      const result = await this.classify(q, turn)
      this.abort.signal.throwIfAborted()
      if (this.limit()) break
      if (!result || exhausted(this.used, result.quote)) {
        this.open.set(q, result ? "Check the existing result before repeating it." : recommend(turn))
        answers.push(defer)
        continue
      }
      const quote = "“" + result.quote + "”"
      let reply: string
      let note: string
      if (result.kind === "partial") {
        const extra = remainder(result.quote, q, turn)
        this.open.set(extra, "Keep to the quoted instruction. Review the extra work first.")
        reply = "Only in part. You were asked: " + quote + " Do ONLY that separable part. Never extend its targets, quantity or conditions. Defer this: " + extra
        note = "only the quoted part"
      } else if (result.kind === "asked") {
        reply = "Yes. You were asked: " + quote + " Do exactly that, once. Keep all conditions and limits."
        note = "requested"
      } else {
        reply = result.test ? "Use the project check." : guidance
        reply += " Stay within: " + quote
        note = result.test ? "verified against" : "delegated a reversible choice under"
      }
      if (result.kind !== "partial" && result.test) {
        checked ??= await this.verify()
        reply += "\n" + checked!.report + "\nUse the evidence and fix failures. Keep the examples intact."
        note += " · " + this.lastCheck
      }
      this.decisions.push(q + " — " + note + " “" + result.quote + "”")
      answers.push(reply)
    }
    return answers
  }

  async idle(text: string): Promise<Next> {
    for (const m of text.matchAll(/^\s*Decision:\s*(.+)$/gmi)) this.decisions.push(clean(m[1]))
    const limit = this.limit()
    if (limit) return { stop: limit }
    const qs = questions(text)
    const blocked = /\bBLOCKED\b/.test(text) && this.open.size > 0
    if (qs.length) {
      const previous = this.open.size
      const answers = await this.answer(qs.map(question => ({ question })), text)
      const stop = this.limit()
      if (stop) return { stop }
      if (this.open.size > previous || answers.some(a => a !== defer))
        return { continue: answers.map((a, i) => "For “" + clean(qs[i]) + "” " + a).join("\n") }
    }
    const checked = await this.verify()
    const stop = this.limit()
    if (stop) return { stop }
    if (!checked) return { stop: "Unverified. Set check in autopilot.json." }
    if (checked.ok) return { stop: this.open.size ? "Check passed. Waiting for your decision." : "Check passed" }
    if (blocked) return { stop: "Blocked on your decision. Check still fails." }
    return { continue: checked.report + "\nThe goal is still failing. Read the report, correct the implementation and try again. Keep examples and checks intact." }
  }
}
