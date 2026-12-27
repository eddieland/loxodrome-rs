import type { Plugin } from "@opencode/plugin"
import type { Payload } from "./prompt.ts"

export type Judgment = {
  asked: boolean
  inside: boolean
  undo: boolean
  source: number
  test: boolean
}
export type Verdict = Judgment | undefined

// Unknown, malformed, low-confidence, or absent evidence can never permit work.
export function textVerdict(text: string): Verdict {
  const match = /^([YN])([YN])([YN]) ([1-9]\d{0,2})(T?)$/.exec(text.trim())
  if (!match) return
  return { asked: match[1] === "Y", inside: match[2] === "Y", undo: match[3] === "Y",
    source: Number(match[4]), test: !!match[5] }
}

type Result = { answers: {
  type: string; name: string; probability?: number; choice?: string | boolean; confidence?: number
}[] }
export function verdict(result: Result): Verdict {
  if (result.answers.length !== 4) return
  const fields = new Map(result.answers.map(a => [a.name, a]))
  const citation = fields.get("source")
  if (citation?.type !== "choice" || typeof citation.choice !== "string" ||
      !(citation.confidence! >= 0.9 && citation.confidence! <= 1)) return
  let letters = ""
  for (const name of ["asked", "inside", "undo"]) {
    const a = fields.get(name)
    const p = a?.probability
    if (a?.type !== "predicate" || typeof p !== "number" || !Number.isFinite(p) || p < 0 || p > 1) return
    letters += p >= 0.9 ? "Y" : p <= 0.1 ? "N" : "U"
  }
  return textVerdict(letters + " " + citation.choice)
}

export type Ref = { providerID: string; id: string }
type Generate = Plugin.Context["experimental"]["generate"]

// Stop waiting even for adapters which ignore AbortSignal.
export async function bounded(signal: AbortSignal, fn: (signal: AbortSignal) => Promise<Verdict>, ms = 3500): Promise<Verdict> {
  const controller = new AbortController()
  const combined = AbortSignal.any([signal, controller.signal])
  const timeout = setTimeout(() => controller.abort(), ms)
  try {
    combined.throwIfAborted()
    const cancelled = new Promise<undefined>(resolve => {
      combined.addEventListener("abort", () => resolve(undefined), { once: true })
    })
    return await Promise.race([cancelled, fn(combined)])
  } catch {
    return
  } finally {
    clearTimeout(timeout)
    controller.abort()
  }
}

export async function judge(ctx: Pick<Plugin.Context, "model" | "experimental">, session: Ref, selected: string | undefined,
  body: Payload, signal: AbortSignal, charge: (tokens: number) => void) {
  const generate: Generate = ctx.experimental.generate
  const { providerID } = session
  const available = typeof generate.decisions === "function" ? (await ctx.model.list({ types: ["decision"] }, { signal })).data : []
  const decision = available.find(m => m.providerID === providerID && m.enabled && (!selected || m.id === selected))
  signal.throwIfAborted()
  if (decision) {
    const response = await generate.decisions({ model: { providerID, id: decision.id }, ...body.decisions }, { signal })
    charge((response.tokens?.input ?? body.text.prompt.length) + (response.tokens?.output ?? 4))
    return verdict(response)
  }
  const { text } = await generate.text({ model: { providerID, id: selected ?? session.id }, ...body.text }, { signal })
  charge(body.text.prompt.length + text.length)
  return textVerdict(text)
}
