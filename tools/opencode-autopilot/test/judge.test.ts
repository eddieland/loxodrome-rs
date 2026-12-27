import { test } from "node:test"
import assert from "node:assert/strict"
import { bounded, judge, textVerdict, verdict } from "../src/judge.ts"
import { request } from "../src/prompt.ts"
import type { Plugin } from "@opencode/plugin"

const body = request("Should I split this?", ["Keep it small."], { person: ["the legal limit"], decide: [] })
const scores = [
  { name: "asked", type: "predicate", probability: 0.01 },
  { name: "inside", type: "predicate", probability: 0.99 },
  { name: "undo", type: "predicate", probability: 0.99 },
  { name: "source", type: "choice", choice: "1", confidence: 0.99 }
]

test("three confident independent predicates and an evidence reference", () => {
  assert.deepEqual(verdict({ answers: scores }), { asked: false, inside: true, undo: true, source: 1, test: false })
  for (const probability of [0.51, 0.89, NaN, 1.2, -1]) {
    assert.equal(verdict({ answers: [{ ...scores[1], probability }, scores[0], ...scores.slice(2)] }), undefined)
  }
  assert.equal(verdict({ answers: [...scores.slice(0, 3), { ...scores[3], confidence: 0.6 }] }), undefined)
  assert.deepEqual(textVerdict("YYY 2T"), { asked: true, inside: true, undo: true, source: 2, test: true })
  for (const response of ["yes", "asked", "unsure", "{}", "YYY 0", "NUY 1", "YYY 1. Sure!", "YYY -1"])
    assert.equal(textVerdict(response), undefined)
})

test("hanging, rejected and cancelled requests all go to the person", async () => {
  const run = new AbortController()
  assert.equal(await bounded(run.signal, () => new Promise(() => {}), 20), undefined)
  assert.equal(await bounded(run.signal, async () => { throw Error("bad provider") }), undefined)
  run.abort()
  assert.equal(await bounded(run.signal, async () => textVerdict("NYY 1T")), undefined)
})

test("same-provider decision model takes precedence, other providers are never a fallback", async () => {
  const calls: string[] = []
  const ctx = {
    model: { list: async () => ({ data: [
      { providerID: "elsewhere", id: "tiny", enabled: true },
      { providerID: "local", id: "judge", enabled: true }
    ] }) },
    experimental: { generate: {
      decisions: async (req: typeof body.decisions & {model: {providerID: string; id: string}}) => {
        calls.push("decisions " + req.model.providerID + "/" + req.model.id)
        assert.deepEqual(req.questions, body.decisions.questions)
        return { answers: scores }
      },
      text: async ({ model }: {model: {providerID: string; id: string}}) => {
        calls.push("text " + model.providerID + "/" + model.id)
        return { text: "NYY 1" }
      }
    } }
  } as unknown as Plugin.Context
  const here = { providerID: "local", id: "session" }
  for (const name of [undefined, "tiny"]) {
    const result = await judge(ctx, here, name, body, new AbortController().signal, () => {})
    assert.deepEqual(result, textVerdict("NYY 1"))
  }
  assert.deepEqual(calls, ["decisions local/judge", "text local/tiny"])
})
