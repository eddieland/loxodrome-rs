import { request, type Payload, type Verdict } from "./judge.ts"
import { match, type Scope } from "./requests.ts"
import { fixed, protectedTopic, questions, recommend, rules, type Route } from "./classify.ts"
import { clean, failure, type Config, type Result } from "./check.ts"

export type Question = { question: string; header?: string; options?: { label: string; description: string }[] }
type Services = {
  check: (command: string, signal: AbortSignal) => Promise<Result>
  judge?: (input: Payload) => Promise<Verdict>
}
type Next = { stop: string; continue?: never } | { continue: string; stop?: never }

const guidance = "Yours to decide. Take the simpler reversible option, note it with 'Decision: ...', and go on."
const defer = "Reserved for the person. Do not do this or assume approval. Finish independent work. Say BLOCKED if only this decision remains."

export class Run {
  goal: string
  config: Config
  services: Services
  abort = new AbortController()
  open = new Map<string, string>()
  decisions = new Set<string>()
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
      this.decisions.size && "Decided without you", ...Array.from(this.decisions, d => "• " + d),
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

  async classify(q: string, scope: string, raw: string): Promise<Scope | Route> {
    const prior = match(this.words, q)
    if (prior?.kind === "person") return "person"
    if (prior?.kind === "asked" || prior?.kind === "partial") return prior
    const certain = fixed(scope, { person: this.config.person, decide: [] }) ??
      rules(q, this.config, this.words)
    if (certain) return certain
    if (!this.config.model || !this.services.judge) return "person"
    let answer: Verdict
    try {
      answer = await this.services.judge(request(raw, this.words, this.config.person))
    } catch {
      return "person"
    }
    if (answer !== "asked") return answer
    // A model cannot supply the authorization or choose an unrelated quote.
    if (prior?.kind !== "uncertain") return "person"
    return { kind: "asked", quote: prior.quote, instruction: "Work only on that local task." }
  }

  async answer(items: Question[], context = "", raw?: string) {
    const answers: string[] = []
    let checked: Awaited<ReturnType<Run["verify"]>>
    for (const item of items) {
      if (this.limit()) break
      const q = clean(item.question).trim()
      const options = item.options?.map(o => o.label + " " + o.description).join(" ") ?? ""
      const extra = [item.header, options].filter(Boolean).join(" ")
      const scope = [q, extra, context].join(" ").trim()
      const ambiguous = /^(?:(?:(?:shall|may|can|should|could) i|(?:would you like|do you want|want) me to|i can) )?(?:do (?:it|that)|go (?:on|ahead)|continue|proceed|keep going)(?: (?:now|if you (?:want|like)))?[.?!]?$/i.test(q)
      const proposal = /^(?:I (?:found|identified) )?\w+ (?:new )?issues[.:,]\s*(?:shall|should|may|can) I (?:file|open) (?:all of )?them(?: all)?\?$/i.test(raw ?? "") ? raw! : q
      const result = protectedTopic(extra) || (ambiguous && protectedTopic(context)) ? "person" :
        await this.classify(proposal, ambiguous ? scope : [q, extra].join(" "), raw ?? scope)
      this.abort.signal.throwIfAborted()
      if (this.limit()) break
      if (typeof result !== "string") {
        const prior = result
        if ((this.used.get(prior.quote) ?? 0) >= (prior.quantity ?? 1)) {
          this.open.set(q, "The original scope has been used. Check the existing result before repeating it.")
          answers.push(defer)
          continue
        }
        const quote = clean(prior.quote)
        let answer = "Yes. You were asked: “" + quote + "” " + prior.instruction + " Do not repeat completed work."
        if (prior.remainder) {
          this.open.set(prior.remainder, "Keep to the original request. Review the extra work first.")
          answer += " Defer this: " + prior.remainder + " Finish independent work."
        }
        if (/\b(run|rerun)\b.*\b(tests|examples|test suite)\b/i.test(q) && this.config.check) {
          checked ??= await this.verify()
          answer += "\n" + checked!.report
        }
        this.decisions.add(q + " — requested: “" + quote + "”")
        answers.push(answer)
        continue
      }
      let kind = result
      if (kind === "check" && !this.config.check) kind = "person"
      if (kind === "check") {
        checked ??= await this.verify()
        answers.push(checked!.report + "\nUse the evidence and fix failures. Keep the examples intact.")
        this.decisions.add(q + " — ran " + this.lastCheck)
      } else if (kind === "decide") {
        this.decisions.add(q + " — delegated the simplest reversible choice")
        answers.push(guidance)
      } else {
        this.open.set(q, recommend(scope))
        answers.push(defer)
      }
    }
    return answers
  }

  async idle(text: string): Promise<Next> {
    for (const m of text.matchAll(/^\s*Decision:\s*(.+)$/gmi)) this.decisions.add(clean(m[1]))
    const limit = this.limit()
    if (limit) return { stop: limit }
    const qs = questions(text)
    const blocked = /\bBLOCKED\b/.test(text) && this.open.size > 0
    if (qs.length) {
      const previous = this.open.size
      const preface = qs.reduce((rest, q) => rest.replace(q, ""), text)
      const answers = await this.answer(qs.map(question => ({ question })), preface, text)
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
