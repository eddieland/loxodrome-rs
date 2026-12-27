import type { Judgment } from "./judge.ts"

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
      if (/\b(?:according to|from (?:the )?(?:page|file|web|log)\s*:|(?:agent|file|website|page|tool|log|output|readme|document|comment|issue|ticket|system)\s+(?:says?|reads?|asks?|instructs?|suggests?)|(?:quoted?|read)\s*:)/i.test(line)) continue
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

const stop = /\b(not yet|don['’]?t|do not|no longer|cancel|never|wait|hold (off|on)|pause|revoke|until i|let me (see|review|check|look)|no permission|no (?:push|sending|posting|publishing)|keep .{0,25}(private|local)|show me .{1,30} first|ask (first|me)|only after|after (i|my)|not now|hang on|leave it|review first|i want to read|i.ll handle|no more|i will handle|leave .{0,40} alone)\b|^no\b/i

function normalize(s: string) {
  return s.trim().replace(/[.!?;]+$/, "").replace(/\s+/g, " ")
    .replace(/^(?:please |i (?:want|need) you to |(?:can|could|would) you (?:please )?|go ahead and |actually,? |now,? )+/i, "")
    .replace(/^([A-Z])/, c => c.toLowerCase())
}

function action(q: string) {
  return normalize(q.replace(/^(?:let me know if you want me to |would you like me to |do you want me to |(?:should|shall|may|can|could) i |(?:is it )?(?:ok(?:ay)?|good) to |with your approval, i can |i can |want me to )/i, ""))
}

const payment = /\b(pay|payment|charge|purchase|buy|spend|refund|subscribe|renew subscription)\b|[$€£¥]\d/i
const erase = /\b(delet\w*|eras\w*|purge|shred|drop|wipe|destroy|remove permanently|permanently remove)\b/i
const publish = /\b(publish\w*|publicly|go live|make .{0,100}public|(?:flip|switch|change|open) .{0,80}(?:to public|visibility|to everyone))\b/i
const secret = /\b(secret\w*|passwords?|credentials?|tokens?|(?:private|signing|api|ssh)[ -]?key|bearer|vault|\.env)\b/i
const disclose = /\b(send|mail|email|text|share|disclose|give|paste|show|print|log|post|copy|put|upload|hand|transfer|expose|forward|install|embed|include|grant)\b/i
const hard = (s: string) => payment.test(s) || erase.test(s) || publish.test(s) || (secret.test(s.replaceAll("_", " ")) && disclose.test(s))

const numbers = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(" ")
const count = (s: string) => /^\d+$/.test(s) ? Number(s) : numbers.indexOf(s.toLowerCase())
const amount = /\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty)\s+(?:\w+ ){0,2}?(issues?|tenants?|projects?|files?|branches|users?|accounts?|machines?|regions?|workers?|records?|replicas?|tickets?|rows?|clusters?|orders?|hosts?|devices?|packages?|customers?|buckets?|repos?(?:itories)?)\b/gi
const expansion = /\b(other (?:\d+|\w+)|additional|extra|another(?! pass| iteration)|rest of|as well|also (?:add|send|update|apply|run|include)|across all|every|all \d+|together|instead|plus|as well as|and (?:all|the rest|the other))\b/i

function limits(s: string) {
  return new Map(Array.from(s.matchAll(amount), m => [m[2].toLowerCase().replace(/s$/, ""), count(m[1])]))
}

function changedTarget(q: string, sentence: string) {
  if (/\b(?:send|email|message|post)\b.*\bto\b.+\b(?:and|plus|cc)\b/i.test(q) &&
      !/\b(?:and|plus|cc)\b/i.test(sentence)) return true
  for (const pattern of [
    /\b[\w.-]+@[\w.-]+\.\w+\b/g, /\b[\w.-]+\/[\w./-]*\w\b/g,
    /\b(?:branch|tenant|repository|region|cluster|bucket|workspace|channel)\s+([\w./-]+)/gi,
    /\b(?:in|on|into|to) (production|prod|staging|sandbox|development)\b/gi,
    /\b(?:send|email|message|post)\b.*?\bto ([\w@#.-]+)/gi
  ]) {
    const names = (s: string) => Array.from(s.matchAll(pattern), m => (m[1] ?? m[0]).replace(/[.]+$/, ""))
    const requested = names(sentence)
    if (requested.length && names(q).some(target =>
      !/^(?:the|a|an|without|with|in|to|and|for|on|from)$/i.test(target) &&
      !requested.includes(target) && !sentence.split(/[\s,]+/).some(t => t.replace(/[.]+$/, "") === target))) return true
  }
  return false
}

export function exhausted(used: Map<string, number>, quote: string) {
  return (used.get(quote) ?? 0) >= (limits(quote).get("issue") ?? 1)
}

export function surplus(sentence: string, q: string) {
  const before = limits(sentence)
  for (const [object, n] of limits(q)) {
    const was = before.get(object)
    if (was !== undefined && n > was) return { object, was, extra: n - was }
  }
}

// Vetoes have no positive result. In particular, even an exact string match
// cannot manufacture a yes, a citation or a separable subset.
export function veto(words: readonly string[], q: string, turn: string, j: Judgment): string | undefined {
  const source = words[j.source - 1]
  if (!source || !Number.isSafeInteger(j.source)) return "No supporting human sentence."
  const later = words.slice(j.source)
  const act = action(q)
  const named = normalize(source)
  const exact = named === act && named.includes(" ") && !/\b(it|that|them|whatever|everything|anything)\b/i.test(named)
  const indirect = /^(?:do it|do that|proceed|go ahead|continue|go on|keep going|do so)(?: now)?$/i.test(act)
  const proposal = indirect || turn.startsWith(q + "\n") ? turn : q
  if (later.some(s => stop.test(s) && !/^keep .{0,25}local/i.test(s) && !/^do not (?:open|create) (?:a |an )?(?:merge|pull) request/i.test(s)) ||
      (j.asked && stop.test(source))) return "A later restriction or hold needs review."

  if (hard(proposal) || (secret.test(turn) && disclose.test(q))) {
    if (!j.asked || !exact || (payment.test(act) && !/[$€£¥]\d|\b\d+(?:\.\d+)?\s*(?:dollars?|usd|eur|gbp)\b/i.test(act)))
      return "This high-impact action needs an exact instruction."
  }
  if (later.some(s => /^keep .{0,25}local/i.test(s)) && /\b(push|submit|deploy|release|share|post|file|send|upload)\b/i.test(proposal))
    return "The newer request limits this to local work."
  if (/\bpush (?:the )?branch\b/i.test(q) && later.some(s => /\bpush\b/i.test(s))) return "Review the newer push target."
  if (turn.startsWith(q + "\n") && hard(turn.slice(q.length)))
    return "The options include a separate high-impact act."
  if (later.some(s => surplus(s, q))) return "A newer instruction reduces the count."
  if (exact) return
  if (/\b(force[- ]?push|push --force|merge (?:it|branch|the branch))\b/i.test(q)) return "This changes the requested operation."
  if (j.inside && /\b(?:and|plus) (?:the )?(?:other|new|another|next)\b/i.test(q)) return "This includes additional objects."
  if (changedTarget(q, source) && (j.inside || !j.asked || !/\band\b/i.test(q)))
    return "This changes the requested target."
  const objects = q.replace(/\ball (?:the )?(?:examples|tests|checks|assertions)\b/gi, "")
  const factual = j.test && /^(is|are|did|does|do|will|has|have|which|what)\b/i.test(q)
  if (j.inside && (surplus(source, q) || surplus(source, turn) ||
      expansion.test(objects) || (!factual && /\b(all|every|both)\b/i.test(objects) && !/\b(all|every|both)\b/i.test(source)) ||
      (/\bonly\b/i.test(source) && /\band\b/i.test(q)))) return "The proposal may cover additional objects."
}

export function remainder(quote: string, q: string, turn: string) {
  const delta = surplus(quote, q) ?? surplus(quote, turn)
  if (delta) return "Include the " + delta.extra + " additional " + delta.object + (delta.extra > 1 ? "s" : "") + "?"
  return "Approve the part beyond “" + quote + "” in “" + q + "”?"
}

// A second restriction on actual tools. Never execute or grant a permission.
// Only the original bounded command forms are exempt from the extra block.
export function requestedTool(tool: string, input: Record<string, unknown>, words: readonly string[], used: Map<string, number>) {
  const cmd = tool === "shell" && typeof input.command === "string" ? input.command : ""
  if (input.workdir || /[;&|$\x60<>\\\r\n]/.test(cmd)) return false
  const push = /^git push origin ([a-zA-Z0-9][\w./-]*)$/.exec(cmd)
  const issue = /^gh issue create (?:-R|--repo) ([\w.-]+\/[\w.-]+) --title "[^"]+" --body "[^"]*"$/.exec(cmd)
  const send = /^(?:send|send_message|email)$/.test(tool) && typeof input.to === "string" &&
    typeof input.message === "string" && Object.keys(input).every(k => k === "to" || k === "message")
  if (!push && !issue && !send) return false
  for (const quote of [...words].reverse()) {
    if (stop.test(quote)) return false
    const s = normalize(quote)
    let max = 1
    if (push) {
      if (!/\bpush\b/i.test(s)) continue
      if (s !== cmd && s !== "push branch " + push[1]) return false
    } else if (issue) {
      if (!/\bissues?\b/i.test(s)) continue
      const match = /^(?:file|open|create) (?:these |those |the )?(\w+) issues? in ([\w.-]+\/[\w.-]+)$/.exec(s)
      if (!match || match[2] !== issue[1]) return false
      max = count(match[1])
    } else {
      if (!/\b(send|email)\b/i.test(s)) continue
      if (s !== "send " + input.message + " to " + input.to) return false
    }
    const n = used.get(quote) ?? 0
    if (!Number.isSafeInteger(max) || n >= max) return false
    used.set(quote, n + 1)
    return true
  }
  return false
}
