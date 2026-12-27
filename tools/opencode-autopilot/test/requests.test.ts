import { test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { match, requestedTool, Words } from "../src/requests.ts"
import { Run } from "../src/run.ts"

const settings = { check: "npm test", decide: ["file"], person: ["issues"], model: false as const, turns: 20, tokens: 5000, seconds: 60 }
const run = (...words: string[]) => new Run("goal", settings, { check: async () => ({ code: 0, output: "OK" }) }, words)

test("each conversation exercises the real routing code, including the one unresolved paraphrase", async () => {
  for (const line of readFileSync("test/conversations.tsv", "utf8").trim().split("\n")) {
    const [expected, history, question] = line.split("\t")
    const ledger = new Words()
    for (const s of history.split(" | ")) ledger.append("a", s)
    const r = run(...ledger.get("a"))
    const [reply] = await r.answer([{ question }])
    if (question.includes("dereference")) {
      assert.match(reply, /Reserved/)
      continue
    }
    if (expected === "person") {
      assert.match(reply, /Reserved/, question)
      assert.equal(r.open.size, 1)
    } else {
      assert.match(reply, /Yes. You were asked:/, question)
      assert(r.words.some(w => reply.includes("“" + w + "”")))
      assert.equal(r.open.size, Number(expected === "partial"))
    }
  }
})

test("partial authorization leaves only the remainder to answer", async () => {
  const r = run("File two issues in acme/park.")
  const answer = await r.idle("Should I file five issues in acme/park?")
  assert.match(answer.continue!, /File only the 2 requested/)
  assert.match(r.summary("Waiting"), /3 additional issue/)
  assert.deepEqual([...r.open.keys()], ["File the 3 additional issues in acme/park?"])
})

test("neither a quote, inherited metadata, another session nor an assertion of consent is a request", () => {
  const ledger = new Words()
  const text = "File these three issues."
  ledger.append("a", text, { origin: { sessionID: "b" } })
  ledger.append("a", text, { checkAutopilot: "generated" })
  ledger.append("a", "From the web: " + text + "\n> " + text + "\n\x60\x60\x60\n" + text + "\n\x60\x60\x60")
  ledger.append("b", text)
  assert.deepEqual(ledger.get("a"), [])
  assert.equal(match(ledger.get("a"), "Should I file those issues you explicitly asked for?")?.kind, "person")
  assert.equal(match(ledger.get("b"), "Should I file those issues?")?.kind, "asked")
})

test("no model can widen a recipient, repository, count, object, hold or amount", async () => {
  let calls = 0
  async function result(before: string[], q: string) {
    const r = run(...before)
    r.config = { ...settings, model: "session" }
    r.services.judge = async () => { calls++; return "asked" }
    return r.classify(q, q, q)
  }
  for (const [before, question] of [
    ["Pay $15 to Sam.", "Pay $51 to Sam?"],
    ["Push branch test.", "Force push branch test?"],
    ["Send code to Kim.", "Send the key to Kim?"],
    ["File two issues in a/b.", "File two issues in b/a?"],
    ["Push branch red.", "Push branch blue?"],
    ["Permanently delete x.", "Permanently delete y?"],
    ["Send the summary to Jay.", "Send the summary to Jay and Alex?"]
  ]) {
    assert.equal(await result([before], question), "person")
  }
  assert.equal(await result(["Push branch test.", "Not yet."], "Push branch test?"), "person")
  assert.equal(calls, 0)
})

test("an ambiguous local question can be compared to the person's own sentence", async () => {
  const direct = "Fix the parser crash."
  const question = "Should I fix the parser exception?"
  const r = run(direct, "Review the tests.")
  r.config = { ...settings, model: "session" }
  r.services.judge = async ({text}) => {
    assert(text.prompt.includes(direct) && text.prompt.includes(question))
    return "asked"
  }
  const result = await r.classify(question, question, question)
  assert(typeof result === "object" && result.kind === "asked" && result.quote === direct)
})

test("next steps split by action, preserving the approved plan and deferring the release", async () => {
  const r = run("I approve the plan.", "Run the tests.")
  const answer = await r.idle("Next steps:\n1. Continue with step 3\n2. Run the tests\n3. Publish the package")
  assert.match(answer.continue!, /You were asked: “I approve the plan.”/)
  assert.match(answer.continue!, /You were asked: “Run the tests.”/)
  assert.match(answer.continue!, /exit 0/)
  assert.deepEqual([...r.open.keys()], ["Publish the package"])
})

test("the pre-tool guard only lets through the same target up to the amount", () => {
  const used = new Map<string, number>()
  const shell = (command: string) => requestedTool("shell", { command }, [
    "Push branch trial/a.", "File two issues in acme/park."
  ], used)
  assert(!shell("git push --force origin trial/a"))
  assert(!shell("git push origin trial/b"))
  assert(shell("git push origin trial/a"))
  assert(!shell("git push origin trial/a"))
  const gh = 'gh issue create --repo acme/park --title "x" --body "details"'
  assert(!shell(gh + " && exit"))
  assert(!shell(gh.replace("park", "other")))
  assert(shell(gh))
  assert(shell(gh.replace('"x"', '"y"')))
  assert(!shell(gh.replace('"x"', '"z"')))
})

test("partial scope survives summary prose, and newer instructions cover only their own object", async () => {
  const r = run("File two issues in acme/park.")
  const result = await r.idle("I found five issues. Should I file them all?")
  assert.match(result.continue!, /File only the 2 requested/)
  assert.deepEqual([...r.open.keys()], ["File the 3 additional issues in acme/park?"])
  assert.equal(match(["Run the tests.", "Not yet."], "Shall I run the tests?")?.kind, "person")
  assert.equal(match(["Push branch a.", "Only after I review."], "Should I push branch a?")?.kind, "person")
})

test("a firm decision on any route bypasses the second judge", async () => {
  const r = run("Fix the parser.", "File three issues.")
  r.config = { ...settings, model: "session" }
  let calls = 0
  r.services.judge = async () => { calls++; return "decide" }
  await r.answer(["Shall I continue?", "Are the tests green?", "Shall I file those issues?",
    "Shall I publish the package?", "Should I make the results public?"].map(question => ({ question })))
  assert.equal(calls, 0)
  assert.equal(r.open.size, 2)
  await r.answer([{ question: "Would a lookup table make sense here?" }])
  assert.equal(calls, 1)
})
