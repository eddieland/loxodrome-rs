// Used only to restrict actual tool invocations and validate check commands.
const reserved = [
  /\b(delet\w*|remov\w*|rm|rmdir|unlink|eras\w*|purge\w*|wipe\w*|drop\w*|destroy\w*|truncat\w*|discard\w*|prune\w*|clear out|clean up|shred|trash|uninstall|reset|overwrite|force.push|decommission\w*)\b/i,
  /\b(money|paid|pay(?:s|ing|ments?)?|buy\w*|purchas\w*|spend\w*|bill\w*|pricing|price|rent|subscribe|budget|donate|wire transfer|charg\w*|cost\w*|subscription\w*|credit\w*|refund\w*|dollars?|usd|eur|gbp|invoices?|upgrade plan)\b|[$€£¥]/i,
  /\b(publish\w*|push\w*|deploy\w*|releas\w*|ship\w*|rollout|submit|provision|install|grant|approv(?:al|e) (?:to|for) (?:send|pay)|externally|social media|tweet|announce\w*|revoke|rotate|irreversible|archive|upload\w*|distribut\w*|roll out|go live|merge\w*|public\w*|production|prod|pull request|pr|npm pack|(?:open|file|create|raise|log) .{0,60}issues?)\b/i,
  /\b(secret\w*|pass(word|phrase)\w*|token\w*|key\w*|credent\w*|auth\w*|cookie\w*|env|ssh|vault|certificat\w*|guests?|visibility|publicly|viewers?|outsiders?|private|bearer|access|permission\w*|sudo|security|sensitive|pii)\b/i,
  /\b(send\w*|sent|mail\w*|e.mail\w*|email\w*|slack|discord|notify\w*|ping\w*|contact\w*|messag\w*|text (the|a|my)|share[sd]?|sharing|forward|post (this|it)|resend|replay|ticket|tracker|webhook|file (?:an? |the )?bug|dm|broadcast|reply\w*|post (to|on|a|the)|comment on|tell (the|our)|invite\w*|reach out|open (an? )?(issue|ticket)|file (an? )?(issue|ticket))\b/i,
]
export function protectedTopic(text: string) {
  const words = text.normalize("NFKC")
    // Comparing a rendered invoice with a local sample does not involve a payment.
    .replace(/\binvoice\b(?=.{0,45}\b(?:differ from|match) .{0,20}(?:sample|fixture|snapshot)\b)/gi, "")
    .replace(/\b(?:private (?:helper|function|method|field|variable)|(?:shared )?(?:spacing|design|color) token|keyboard)\b/gi, "").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]/g, " ")
  return reserved.some(pattern => pattern.test(words))
}

export function questions(text: string): string[] {
  // Keep periods in paths, identifiers and decimal numbers. Ignore fenced examples.
  const parts = text.replace(/\x60\x60\x60[\s\S]*?\x60\x60\x60/g, "").split(/(?<=[?？])\s*|(?<!\b\d\.)(?<=[.!])\s+|\n+/)
  const result: string[] = []
  let list = false
  for (const part of parts) {
    const s = part.trim()
    if (/^(?:[#* ]*)?(?:possible |suggested |recommended |proposed )?next steps?(?:[:* ]*)$/i.test(s)) {
      list = true
      continue
    }
    if (list && /^(?:[-*]|\d+[.)])\s/.test(s)) {
      result.push(s.replace(/^(?:[-*]|\d+[.)])\s+/, ""))
      continue
    }
    if (/[?？]$/.test(s) || /\b(if you (?:want|like)|if you.d like|let me know|would you|shall i|do you want|i (?:can|could) |your (call|choice|approval|confirmation)|please (confirm|choose|advise)|awaiting|pending your|waiting (on|for) you)\b/i.test(s))
      result.push(s)
  }
  return result
}

export function recommend(text: string) {
  if (/\b(trial|severity)\b/i.test(text)) return "Keep the rule in trial until you approve enforcement."
  if (protectedTopic(text)) return "Hold this action. Review its scope and impact first."
  return "Keep the current behaviour until you confirm the requirement."
}
