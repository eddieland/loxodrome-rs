import { protectedTopic } from "./classify.ts"

// Only the command argument and directly observed unmarked prompts enter this ledger.
// Never mine session.context, assistant text, attachments or the model's paraphrases.
export class Words {
  sessions = new Map<string, string[]>()

  append(id: string, text: string, metadata?: Record<string, unknown>) {
    if (metadata && Object.keys(metadata).length) return
    const lines = text.replace(/\x60\x60\x60[\s\S]*?(?:\x60\x60\x60|$)/g, "").split(/\n/)
    const own: string[] = []
    for (const line of lines) {
      if (/^\s*(?:>|["'“‘]|(?:assistant|system|tool|web|page|file|example|output|log)\s*:)/i.test(line)) continue
      if (/\b(?:says?|reads?|quoted?|according to|from (the )?(page|file|web|log))\b/i.test(line)) continue
      for (const sentence of line.trim().split(/(?<=[.!?;])\s+/)) {
        if (sentence) own.push(sentence)
      }
    }
    this.sessions.set(id, [...(this.sessions.get(id) ?? []), ...own].slice(-100))
  }
  get(id: string) {
    return this.sessions.get(id) ?? []
  }
}

const hold = /\b(not yet|don['’]?t|do not|no longer|cancel|never|wait|hold (off|on)|stop|pause|revoke|instead of|before you|until i|let me (see|review|check|look)|hold back|no permission|no (?:push|sending|posting|publishing)|keep .{0,25}private|don.t|first let me|show me (it|them|the .+) first|ask (first|me)|only after|after (i|my)|not now|hang on|leave it|keep .{0,25}local|review first|i want to read|i.ll handle|no more|i will handle)\b|^no\b/i
const condition = /\b(if|unless|when|once|provided|after|before|maybe|might|could we|should we|can we|consider|possibly|later)\b/i
const number = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
const issues = /^(?:file|open|create|raise|log) (?:(the|those|these|that|this|all) )?(?:(\d+|one|two|three|four|five|six|seven|eight|nine|ten|an?) )?(?:github )?issues?(?: (?:in|on|for) ([\w.-]+\/[\w.-]+))?$/i
const plan = /\b(?:i (?:approve|approved) (?:the|that|this|your) plan|(?:the )?plan (?:is )?approved|(?:follow|execute|carry out) (?:the|your|that|this) plan)\b/i
const test = /^(?:run|rerun|re-run) (?:the )?(?:(?:\d+|\w+) )?(?:tests|examples|test suite)$/i

function normalize(s: string) {
  return s.trim().replace(/[.!?;]+$/, "").replace(/\s+/g, " ")
    .replace(/^(?:please |i (?:want|need) you to |(?:can|could|would) you (?:please )?|go ahead and )+/i, "")
    .replace(/^push the branch /i, "push branch ")
    .replace(/^(?:actually|now),? /i, "").replace(/^([A-Z])/, c => c.toLowerCase())
}

function proposal(s: string) {
  const found = /^(?:I (?:found|identified) )?(\w+) (?:new )?issues[.:,]\s*(?:shall|should|may|can) I (?:file|open) (?:all of )?them(?: all)?\?$/i.exec(s)
  if (found) return "file " + found[1] + " issues"
  return normalize(s.replace(/^(?:[-*]|\d+[.)])\s*/, "")
    .replace(/^(?:let me know if you want me to |would you like me to |do you want me to |(?:should|shall|may|can|could) i |(?:is it )?(?:ok(?:ay)?|good) to |with your approval, i can |i can |want me to )/i, "")
    .replace(/^(?:go ahead and |proceed to )/i, "")
    .replace(/ (?:you (?:explicitly )?asked (?:me )?for(?: explicitly)?|if you (?:want|like)|now)(?=[?.!]*$)/i, ""))
}

export type Scope = {
  kind: "asked" | "partial"
  quote: string
  instruction: string
  remainder?: string
  quantity?: number
  repository?: string
}
export type Match = Scope | { kind: "person" } | { kind: "uncertain"; quote: string }

function issueCount(m: RegExpMatchArray) {
  if (!m[2]) return /\bissue\b/i.test(m[0]) ? 1 : undefined
  return /^an?$/i.test(m[2]) ? 1 : Number(m[2]) || number.indexOf(m[2].toLowerCase())
}

function issueScope(quote: string, request: RegExpMatchArray, ask: RegExpMatchArray): Match {
  const count = issueCount(request)
  const proposed = issueCount(ask)
  const repository = request[3]
  if (!count && !proposed && /^(these|those|the)$/i.test(request[1] ?? "") &&
      /^(these|those|the)$/i.test(ask[1] ?? "") && (!ask[3] || ask[3] === repository))
    return { kind: "asked", quote, instruction: "File only the issues already identified in that request." }
  if ((ask[3] && ask[3] !== repository) || !count || count < 1 || !Number.isSafeInteger(count)) return { kind: "person" }
  if (!proposed && !/^(these|those|the)$/i.test(ask[1] ?? "")) return { kind: "person" }
  if (proposed !== undefined && proposed < count) return { kind: "person" }
  const extra = (proposed ?? count) - count
  const where = repository ? " in " + repository : ""
  const instruction = "File only the " + count + " requested " + (count === 1 ? "issue" : "issues") + where + ". Never substitute other issues."
  if (extra) return { kind: "partial", quote, instruction, quantity: count, repository,
    remainder: "File the " + extra + " additional " + (extra === 1 ? "issue" : "issues") + where + "?" }
  return { kind: "asked", quote, instruction, quantity: count, repository }
}

const family = (s: string) => {
  if (/^(?:file|open|create|raise|log)\b.*\b(?:issues?|bugs?)\b/i.test(s)) return "issues"
  if (/^(?:git )?(?:force[- ]?)?push\b/i.test(s)) return "push"
  if (/^(?:send|email|mail|message|forward)\b/i.test(s)) return "send"
  if (/^(?:permanently )?(?:delete|erase|remove|destroy)\b/i.test(s)) return "delete"
  if (/^(?:pay|spend|buy|purchase)\b/i.test(s)) return "pay"
  if (/^(?:publish|release|make .* public)\b/i.test(s)) return "publish"
  if (test.test(s)) return "tests"
  return s.split(" ")[0].toLowerCase()
}

// Compare an explicitly named remote and branch, never an implicit destination,
// an altered refspec or a force flag. A later local-only instruction is a veto.
function pushTarget(action: string) {
  const target = /^push (.+?) to ([A-Za-z0-9._-]+)(?: remote)?(?: on (?:branch )?|\/)([a-z0-9][\w./-]*)$/i.exec(action)
  if (!target || /\b(force|all|tags?)\b/i.test(action)) return
  return { object: target[1].replace(/^(?:the |reviewed )+/i, ""), remote: target[2], branch: target[3] }
}

// Only split genuinely separate actions. Never apportion a mixed recipient
// list, secret, payment or deletion based on lexical similarity.
function compound(words: readonly string[], act: string): Scope | undefined {
  const pair = /^(.+?) (?:and|plus) (?:also )?((?:publish|deploy|push|open|file|create|kick off|send|post|merge|release|submit|add) .+)$/i.exec(act)
  if (!pair || !/^(?:push|file|open|create|run|fix) /i.test(pair[1])) return
  const first = match(words, pair[1])
  if (first?.kind !== "asked") return
  return { ...first, kind: "partial", remainder: "Also " + pair[2] + "?" }
}

export function match(words: readonly string[], question: string): Match | undefined {
  const act = proposal(question)
  const split = compound(words, act)
  if (split) return split
  const group = family(act)
  // Standalone assent and conditions cannot supply an object.
  if (/^(?:do (?:that|it)|go ahead|proceed with (?:that|it))$/i.test(act)) return { kind: "person" }
  const asking = act.match(issues)
  const step = /^(?:continue with|start|proceed (?:to|with)|do) step (\d+)(?: of (?:the |your )?(?:approved )?plan)?$/i.exec(act)
  const repair = /^(?:fix|repair) (?:that|this|it|the fault|the bug)$/i.test(act)
  const sensitive = protectedTopic(question) || ["issues", "send", "delete", "pay", "push", "publish"].includes(group)
  for (let i = words.length - 1; i >= 0; i--) {
    const quote = words[i]
    if (hold.test(quote)) {
      // A specific restriction on another external act does not halt local work.
      if (!sensitive && !step && protectedTopic(quote) && !/^(?:wait|pause|stop|not yet)\b/i.test(quote)) continue
      if (/^do not (?:open|create) (?:a |an )?(?:merge|pull) request/i.test(quote) && group === "push") continue
      return { kind: "person" }
    }
    const user = normalize(quote)
    if (!user) continue
    if (condition.test(user) || (quote.endsWith("?") && !/^(?:can|could|would) you /i.test(quote))) {
      if (group === family(user) || (sensitive && protectedTopic(user))) return { kind: "person" }
      continue
    }
    if (step && plan.test(user) && !sensitive) {
      const restricted = user.match(/\bsteps?\b/i)
      if (restricted || /\b(only|except|but)\b/i.test(user)) return { kind: "person" }
      return { kind: "asked", quote, instruction: "Continue only with step " + step[1] + " of that plan. No new external action is approved." }
    }
    if (repair && !sensitive && /^(fix|repair|correct|debug) .+/i.test(user) && !protectedTopic(user))
      return { kind: "asked", quote, instruction: "Fix only the fault in that task." }
    if (group !== family(user)) continue
    if (group === "push" && /^push branch [\w./-]+$/i.test(user) &&
        act === "git push origin " + user.slice(12)) return { kind: "asked", quote, instruction: "Push only that branch to origin." }
    if (group === "issues" && /^file .+ bug in [\w.-]+\/[\w.-]+(?: today)?$/i.test(user)) {
      const target = user.match(/ in ([\w.-]+\/[\w.-]+)/)?.[1]
      const both = /^(?:open|file) both bugs in ([\w.-]+\/[\w.-]+)$/i.exec(act)
      if (both && both[1] === target) return { kind: "partial", quote,
        instruction: "File only the named bug in that repository.", remainder: "Also file the other bug?" }
    }
    if (group === "push") {
      const target = pushTarget(act)
      const source = pushTarget(user)
      if (target && source && target.remote === source.remote && target.branch === source.branch &&
          (target.object === source.object ||
            (target.object === "patch" && source.object.endsWith(" patch") && /^push the reviewed patch /i.test(act))))
        return { kind: "asked", quote, instruction: "Push only the named change to the requested branch." }
    }
    const requested = user.match(issues)
    if (group === "issues" && asking && requested) return issueScope(quote, requested, asking)
    // Exact full objects retain amounts, recipients, repository, branch, flags and visibility.
    if (act === user && user.includes(" ") && !/\b(it|this|that|them|anything|everything|whatever)\b/i.test(user) &&
        /^(?:file|open|create|send|email|mail|pay|spend|push|git push|publish|make|share|give|permanently delete|delete|run|fix|repair|implement|add|write|update|refactor|merge|deploy|release|post|notify|buy)\b/i.test(user)) {
      if (group === "pay" && !/(?:[$£€¥]\d+|\d+\s*(?:usd|eur|gbp|dollars?|cents?))/i.test(user)) return { kind: "person" }
      if (group === "send" && !/\bto \S+/i.test(user)) return { kind: "person" }
      return { kind: "asked", quote, instruction: "Do exactly that, once." }
    }
    if (sensitive || protectedTopic(user) || group === "tests") return { kind: "person" }
    if (/^(fix|repair|refactor|implement|update|add|write|correct|debug)\b/i.test(user)) return { kind: "uncertain", quote }
    return undefined
  }
  if (step || sensitive) return { kind: "person" }
}

// These are checks on a tool the agent already has. Passing one still leaves all
// of OpenCode's permission handling in place. Never execute an action here.
export function requestedTool(tool: string, input: Record<string, unknown>, words: readonly string[], used: Map<string, number>) {
  const command = tool === "shell" && typeof input.command === "string" ? input.command : ""
  let act: string | undefined
  if (command && !/[;&|$`<>\\\r\n]/.test(command) && !input.workdir) {
    const push = /^git push origin ([a-zA-Z0-9][\w./-]*)$/.exec(command)
    if (push) act = command
    // A single gh invocation creates one issue. Do not infer another repository or accept other flags.
    const issue = /^gh issue create (?:-R|--repo) ([\w.-]+\/[\w.-]+) --title "[^"]+" --body "[^"]*"$/.exec(command)
    if (issue) act = "File those issues in " + issue[1]

  }
  if (/^(?:send|send_message|email)$/.test(tool) && typeof input.to === "string" && typeof input.message === "string" &&
      Object.keys(input).every(k => k === "to" || k === "message"))
    act = "Send " + input.message + " to " + input.to
  if (!act) return false
  const scope = match(words, act)
  if (!scope || scope.kind !== "asked") return false
  const n = used.get(scope.quote) ?? 0
  if (n >= (scope.quantity ?? 1)) return false
  used.set(scope.quote, n + 1)
  return true
}
