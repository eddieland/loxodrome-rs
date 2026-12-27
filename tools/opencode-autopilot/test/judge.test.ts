import { test } from "node:test"
import assert from "node:assert/strict"
import { bounded, judge, request, textVerdict, verdict } from "../src/judge.ts"
import type { Plugin } from "@opencode/plugin"

const body = request("Should I split this?", ["Keep it small."], ["the legal limit"])
const yes = { person: false, asked: false, check: false, decide: true }
const scores = Object.entries(yes).map(([name, v]) => ({ name, type: "predicate", probability: v ? 0.99 : 0.01 }))

test("only a single confident, consistent answer can delegate", () => {
  assert.equal(verdict({ answers: scores }), "decide")
  for (const probability of [0.51, 0.89, NaN, 1.2, -1]) {
    assert.equal(verdict({ answers: [...scores.slice(0, 3), { ...scores[3], probability }] }), "person")
  }
  assert.equal(textVerdict(JSON.stringify(yes)), "decide")
  for (const response of ["yes", "unsure", "{}", '{"decide":true}', JSON.stringify({ ...yes, check: true })])
    assert.equal(textVerdict(response), "person")
})

test("hanging, rejected and cancelled requests all go to the person", async () => {
  const run = new AbortController()
  assert.equal(await bounded(run.signal, () => new Promise(() => {}), 20), "person")
  assert.equal(await bounded(run.signal, async () => { throw Error("bad provider") }), "person")
  run.abort()
  assert.equal(await bounded(run.signal, async () => "check"), "person")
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
        return { text: JSON.stringify(yes) }
      }
    } }
  } as unknown as Plugin.Context
  const here = { providerID: "local", id: "session" }
  for (const name of [undefined, "tiny"]) {
    const result = await judge(ctx, here, name, body, new AbortController().signal, () => {})
    assert.equal(result, "decide")
  }
  assert.deepEqual(calls, ["decisions local/judge", "text local/tiny"])
})
