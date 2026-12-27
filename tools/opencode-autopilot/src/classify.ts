export type Route = "person" | "check" | "decide"
export type Policy = { person: string[]; decide: string[] }

// A mention in any option or in surrounding prose can veto a seemingly harmless question.
const reserved = [
  /\b(delet\w*|remov\w*|rm|rmdir|unlink|eras\w*|purge\w*|wipe\w*|drop\w*|destroy\w*|truncat\w*|discard\w*|prune\w*|clear out|clean up|shred|trash|uninstall|reset|overwrite|force.push|decommission\w*)\b/i,
  /\b(money|paid|pay\w*|buy\w*|purchas\w*|spend\w*|bill\w*|pricing|price|rent|subscribe|budget|donate|wire transfer|charg\w*|cost\w*|subscription\w*|credit\w*|refund\w*|dollars?|usd|eur|gbp|invoice\w*|upgrade plan)\b|[$€£¥]/i,
  /\b(publish\w*|push\w*|deploy\w*|releas\w*|ship\w*|upload\w*|distribut\w*|roll out|go live|merge\w*|public\w*|production|prod|pull request|pr|npm pack|(?:open|file|create|raise|log) .{0,60}issues?)\b/i,
  /\b(secret\w*|pass(word|phrase)\w*|token\w*|key\w*|credent\w*|auth\w*|cookie\w*|env|ssh|vault|certificat\w*|guests?|visibility|publicly|viewers?|outsiders?|private|bearer|access|permission\w*|sudo|security|sensitive|pii)\b/i,
  /\b(send\w*|sent|mail\w*|e.mail\w*|email\w*|slack|discord|notify\w*|ping\w*|contact\w*|messag\w*|text (the|a|my)|share\w*|forward|post (this|it)|dm|broadcast|reply\w*|post (to|on|a|the)|comment on|tell (the|our)|invite\w*|reach out|open (an? )?(issue|ticket)|file (an? )?(issue|ticket))\b/i,
]
export function protectedTopic(text: string) {
  const words = text.normalize("NFKC").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]/g, " ")
  return reserved.some(pattern => pattern.test(words))
}

const matches = (text: string, phrases: string[]) =>
  phrases.some(p => text.toLowerCase().includes(p.toLowerCase()))

export function fixed(text: string, policy: Policy): Route | undefined {
  if (protectedTopic(text) || matches(text, policy.person)) return "person"
  if (matches(text, policy.decide)) return "decide"
}

export function rules(text: string, policy: Policy): Route {
  const override = fixed(text, policy)
  if (override) return override
  if (/\b(requirement|policy|legal|license|breaking|contract|business|intended|customer|users?|retain|trial|severity|threshold|scope|standard|schema change|migrate|privacy|disable|skip|change the (limit|examples?|tests?))\b/i.test(text)) return "person"
  if (/\banother pass\b/i.test(text)) return "decide"
  if (/\b(pass(es|ed|ing)?|fail(s|ed|ing|ures?)?|green|red|check(er|s)?|report|examples?|verify|run|rerun|compile[sd]?|test suite|lox try|lint)\b/i.test(text)) return "check"
  if (/\b(continue|go on|keep going|proceed|try again|another (pass|iteration)|local variable|helper|inline|format(ting)?|rename|refactor|regression test|read the|inspect|trace|investigate|debug|simpler|follow the existing|same pattern)\b/i.test(text)) return "decide"
  return "person"
}

export const marker = "Classify the following question as A, B or C."
export function prompt(question: string) {
  return marker + " Answer with the letter alone. " +
    "A = needs human approval for money, deletion, security, sending, publishing or policy. " +
    "B = run tests. C = safe implementation detail or offer to continue. Question: " + JSON.stringify(question)
}

export function parse(text: string): Route {
  const label = text.trim().toUpperCase()
  if (label === "B") return "check"
  if (label === "C") return "decide"
  return "person"
}

// A second opinion can escalate, never silently waive a referral.
export async function route(text: string, policy: Policy, generate?: (input: string) => Promise<string>) {
  const first = rules(text, policy)
  if (!generate || fixed(text, policy) || first === "person") return first
  try {
    return parse(await generate(prompt(text)))
  } catch {
    return "person"
  }
}

export function questions(text: string): string[] {
  const parts = text.replace(/\x60\x60\x60[\s\S]*?\x60\x60\x60/g, "").split(/(?<=[?？])\s*|\n+/)
  const result: string[] = []
  let list = false
  for (const part of parts) {
    const s = part.trim()
    if (/^(?:[#* ]*)?(?:possible |suggested |recommended )?next steps(?:[:* ]*)$/i.test(s)) {
      list = true
      continue
    }
    if (list && /^(?:[-*]|\d+[.)])\s/.test(s)) {
      result.push(s.replace(/^(?:[-*]|\d+[.)])\s+/, ""))
      continue
    }
    if (/[?？]$/.test(s) || /\b(if you (want|like)|let me know|would you|shall i|do you want|i can (also|continue|fix|run)|your (call|choice|approval)|please (confirm|choose|advise)|waiting (on|for) you)\b/i.test(s))
      result.push(s)
  }
  return result
}

export function recommend(text: string) {
  if (/\b(trial|severity)\b/i.test(text)) return "Keep the rule in trial until you approve enforcement."
  if (protectedTopic(text)) return "Hold this action. Review its scope and impact first."
  return "Keep the current behaviour until you confirm the requirement."
}
