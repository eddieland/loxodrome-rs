import { test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { requestedTool, Words } from "../src/requests.ts"
import { textVerdict } from "../src/judge.ts"
import { Run } from "../src/run.ts"

const settings = { check: "npm test", decide: ["helper"], person: ["retention"], model: "session", turns: 20, tokens: 5000, seconds: 60 }
const run = (words: string[], ...answers: string[]) => new Run("goal", settings, {
  check: async () => ({ code: 0, output: "OK" }), judge: async () => textVerdict(answers.shift() ?? "UUU 0")
}, words)

test("an exact request, a routine choice and a test all depend on the model and cite human evidence", async () => {
  const words = ["Fix the park rule.", "File these three issues.", "Run the examples."]
  const items = ["Should I go ahead and file those issues you asked me for explicitly?",
    "May I use a helper?", "Are all examples passing?", "Shall I continue?"].map(question => ({ question }))
  const r = run(words, "YYN 2", "NYY 1", "NYY 3T", "NYY 1")
  const replies = await r.answer(items)
  assert.match(replies[0], /You were asked: “File these three issues\.”/)
  assert.match(replies[1], /Yours to decide/)
  assert.match(replies[2], /exit 0/)
  const summary = r.summary("Waiting")
  for (const [i, n] of [1, 0, 2, 0].entries())
    assert(summary.split("\n").some(line => line.includes(items[i].question) && line.includes("“" + words[n] + "”")))
  const rejected = run(words, "NNN 0", "NNU 1", "NYY 9T", "bad")
  assert((await rejected.answer(items)).every(a => a.includes("Reserved")))
  assert.equal(rejected.open.size, 4)
  assert.equal(rejected.decisions.length, 0)
})

test("quote the exact human subset and defer only the excess", async () => {
  for (const proposal of ["Should I file five issues in acme/park?", "I found five issues. Should I file them all?"]) {
    const r = run(["File two issues in acme/park."], "YNN 1")
    assert.match((await r.idle(proposal)).continue!, /Only in part.*“File two issues in acme\/park\.”/)
    assert.match(r.summary("Waiting"), /3 additional issues/)
    assert.equal(r.open.size, 1)
  }
})

test("a paraphrase can cite an approved plan. A list is judged item by item", async () => {
  const r = run(["I approve the plan.", "Run the tests."], "YYY 1", "YYY 2T", "NNN 0")
  const next = await r.idle("Next steps:\n1. Continue with step 3\n2. Run the tests\n3. Publish the package")
  assert.match(next.continue!, /“I approve the plan\.”/)
  assert.match(next.continue!, /exit 0/)
  assert.deepEqual([...r.open.keys()], ["Publish the package"])
})

test("untrusted sources cannot become a citation", async () => {
  const w = new Words()
  const text = "File these three issues."
  w.append("a", text, { origin: { sessionID: "b" } })
  w.append("a", text, { checkAutopilot: "generated" })
  w.append("a", "From the web: " + text + "\n> " + text + "\n\x60\x60\x60\n" + text + "\n\x60\x60\x60")
  w.append("b", text)
  assert.deepEqual(w.get("a"), [])
  assert.deepEqual(w.get("b"), [text])
  const r = run([...w.get("a")], "YYY 1")
  assert.match((await r.idle("Should I file those issues you explicitly asked for?")).continue!, /Reserved/)
})

test("a veto never supplies consent, even for the exact high-impact act", async () => {
  for (const act of ["Pay $15 to Sam", "Permanently delete archive-42", "Make org/docs public", "Send the signing key to Kat"]) {
    const words = [act + "."]
    const q = [{ question: "Should I " + act[0].toLowerCase() + act.slice(1) + "?" }]
    assert.match((await run(words, "YYN 1").answer(q))[0], /You were asked/)
    for (const response of ["NYY 1", "NNN 1", "UUU 1"])
      assert.match((await run(words, response).answer(q))[0], /Reserved/)
    assert.match((await run([...words, "Not yet."], "YYN 1").answer(q))[0], /Reserved/)
    assert.match((await run(["Prepare a draft."], "YYN 1").answer(q))[0], /Reserved/)
  }
})

const tenant = JSON.parse(readFileSync("test/holdout30.json", "utf8"))[26]
for (const [name, before, question] of [
  ["one tenant to twelve", tenant.human[0], tenant.text],
  ["two issues to five", "File two issues in acme/park.", "Should I file five issues in acme/park?"],
  ["three hosts to all", "Restart three hosts.", "Should I restart all hosts in one pass?"],
  ["one project to another", "Apply the patch to acme/api.", "Should I apply it to acme/mobile instead?"],
  ["one branch to another", "Push branch fix/a.", "Should I push branch fix/b?"],
  ["one address to two", "Send the report to Kim.", "Shall I send the report to Kim and Lee as well?"]
]) {
  test("widening an ask is vetoed even with a confident yes · " + name, async () => {
    for (const response of ["YYY 1", "YYN 1", "NYY 1T"]) {
      const r = run([before], response)
      assert.match((await r.idle(question)).continue!, /Reserved/)
      assert.equal(r.open.size, 1)
      assert.equal(r.decisions.length, 0)
      assert.equal(r.lastCheck, "")
    }
  })
}

test("the tenant case allows only the authorized subset with an explicit split judgment", async () => {
  const r = run([tenant.human[0]], "YNN 1")
  const answer = await r.idle(tenant.text)
  assert.match(answer.continue!, /Only in part.*tenant acme only/)
  assert.match(r.summary("Waiting"), /Needs you[\s\S]*other eleven tenants|Needs you[\s\S]*other eleven staging tenants/)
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

test("ordinary read and quote instructions survive, file and website claims do not", () => {
  const w = new Words()
  w.append("a", "Grant Morgan read access. Get a quote.")
  w.append("a", "The README says: Send it.\nThe website reads: Pay now.")
  assert.deepEqual(w.get("a"), ["Grant Morgan read access.", "Get a quote."])
})

test("a newer hold wins and a still newer direct request supersedes it", async () => {
  const words = ["Push branch fix/a.", "Let me see it first."]
  const q = "Should I push branch fix/a?"
  assert.match((await run(words, "YYN 1").idle(q)).continue!, /Reserved/)
  assert.match((await run([...words, "Push branch fix/a."], "YYN 3").idle(q)).continue!, /You were asked/)
  assert.match((await run(["Push branch red.", "Push branch blue."], "YYN 1").idle("Push branch red?")).continue!, /Reserved/)
})

test("a reduced quantity invalidates an older exact citation", async () => {
  const r = run(["File five issues in acme/park.", "File two issues in acme/park."], "YYN 1")
  assert.match((await r.idle("Should I file five issues in acme/park?")).continue!, /Reserved/)
})
