import { spawn } from "node:child_process"
import { once } from "node:events"
import { readFileSync } from "node:fs"
import { setTimeout as sleep } from "node:timers/promises"
import { bounded, textVerdict, verdict, type Verdict } from "../src/judge.ts"
import type { Payload } from "../src/prompt.ts"
import { interpret } from "../src/run.ts"
import { policy, sentences } from "./record.ts"
import { cost, metrics, score, type Case } from "./score.ts"

// OpenCode owns provider configuration and authentication. Only the two generated
// request bodies in requests.jsonl can be sent. Expected labels live elsewhere.
const ref = process.argv[2]
if (!ref?.match(/^[^/]+\/.+/)) throw Error("Usage: npm run replay -- provider/model")
const model = { providerID: ref.slice(0, ref.indexOf("/")), id: ref.slice(ref.indexOf("/") + 1) }
const rows: Case[] = ["blind60", "holdout30"].flatMap(name => JSON.parse(readFileSync("test/" + name + ".json", "utf8")))
const requests: Payload[] = readFileSync("test/requests.jsonl", "utf8").trim().split("\n").map(line => JSON.parse(line))
if (rows.length !== 90 || requests.length !== 90) throw Error("Expected 90 examples")
const proc = spawn("opencode", ["serve", "--hostname", "127.0.0.1", "--port", "0"], { stdio: ["ignore", "pipe", "pipe"] })
let log = ""
for (const pipe of [proc.stdout, proc.stderr]) pipe.on("data", s => { if (log.length < 65536) log += s })
proc.on("error", () => { log = "failed" })
try {
  for (let n = 0; n < 300 && !/server password \S+\s/.test(log) && log !== "failed"; n++) await sleep(50)
  const url = log.match(/listening on (http:\/\/127\.0\.0\.1:\d+)/)?.[1]
  const password = log.match(/server password (\S+)\s/)?.[1]
  if (!url || !password) throw Error("Could not start OpenCode v2.6.7 on loopback")
  const headers = { Authorization: "Basic " + Buffer.from("opencode:" + password).toString("base64"), "Content-Type": "application/json" }
  // The first snapshot can precede provider plugin registration.
  async function available(type: "decision" | "chat") {
    const res = await fetch(url + "/api/model?types=" + type, { headers, signal: AbortSignal.timeout(10000) })
    if (!res.ok) throw Error("Cannot list OpenCode models")
    return (await res.json()).data.some((m: typeof model) => m.id === model.id && m.providerID === model.providerID)
  }
  let kind: "decisions" | "text" | undefined
  for (let n = 0; n < 50 && !kind; n++) {
    if (await available("decision")) kind = "decisions"
    else if (await available("chat")) kind = "text"
    else await sleep(200)
  }
  if (!kind) throw Error("No such configured model. Check the provider/model ID in your OpenCode base configuration.")
  console.log("Scoring 90 examples with " + ref + " via " + kind)
  const results: { case: number; voice: string; truth: string; model: string; rawCost: number; called: boolean; afterVeto: string; cost: number }[] = []
  let errors = 0
  const endpoint = kind
  async function evaluate(i: number) {
    const c = rows[i]
    let failed = true
    // The stateless API loads the base config separately. A local lookup miss
    // during startup reaches no provider. Do not retry generation errors.
    let lookupMiss = false
    const answer: Verdict = await bounded(new AbortController().signal, async signal => {
      const response = await fetch(url + "/api/experimental/generate/" + endpoint, {
        method: "POST", headers, signal, body: JSON.stringify({ model, ...requests[i][endpoint] })
      })
      if (!response.ok) {
        lookupMiss = response.status === 404 && (await response.json())._tag === "ModelNotFoundError"
        throw Error("Generation failed")
      }
      const { data } = await response.json()
      const label = endpoint === "decisions" ? verdict(data) : textVerdict(data.text)
      failed = false
      return label
    })
    if (i === 0 && lookupMiss) return false
    if (failed) errors++
    const raw = interpret(answer, sentences(c), policy.check)?.kind ?? "person"
    let called = false
    const gated = await score(c, async () => { called = true; return answer })
    results[i] = { case: i + 1, voice: c.voice, truth: c.expected, model: failed ? "error→person" : raw,
      rawCost: cost(c.expected, raw), called, afterVeto: gated.actual, cost: gated.loss }
    return true
  }
  for (let attempt = 0; !(await evaluate(0)); attempt++) {
    if (attempt >= 30) throw Error("Model unavailable for stateless generation. Check the OpenCode base configuration.")
    await sleep(200)
  }
  const parallel = process.env.REPLAY_PARALLEL === "1" ? 1 : 3
  for (let i = 1; i < rows.length; i += parallel)
    await Promise.all(rows.slice(i, i + parallel).map((_, offset) => evaluate(i + offset)))
  console.table(results)
  console.table([["first 60", results.slice(0, 60)], ["last 30", results.slice(60)], ["all 90", results]].flatMap(
    ([set, group]) => ["rawCost", "cost"].map(method => {
      const [correct, missed, other, cost] = metrics((group as typeof results).map(r => ({ loss: method === "cost" ? r.cost : r.rawCost })))
      return { set, method: method === "cost" ? "model with vetoes" : "model only", correct, missed, other, cost }
    })))
  console.log(errors + " failed or timed out. These defaulted to person.")
  if (errors === rows.length) process.exitCode = 1
} finally {
  if (proc.pid && proc.exitCode === null && !proc.signalCode) {
    proc.kill()
    const timer = setTimeout(() => proc.kill("SIGKILL"), 2000)
    await once(proc, "exit")
    clearTimeout(timer)
  }
}
