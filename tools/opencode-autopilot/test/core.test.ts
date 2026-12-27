import { test } from "node:test"
import assert from "node:assert/strict"
import { mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { tmpdir } from "node:os"
import { argv, clean, config, failure, runCheck } from "../src/check.ts"
import { questions, route, rules } from "../src/classify.ts"
import { Run } from "../src/run.ts"

const settings = { check: "npm test", decide: [], person: [], model: false, turns: 20, tokens: 1000, seconds: 60 }
const ok = { code: 0, output: "ok" }
const bad = { code: 1, output: "wrong: expected 3, got 4" }
const make = () => new Run("fix", { ...settings }, { check: async () => ok })

test("mandatory decisions outrank both project phrases and a model", async () => {
  for (const topic of ["delete the backups", "charge this card", "publish the docs", "read secrets",
    "send a message", "drop the table", "git push", "notify Jo", "rotate apiKey", "give guests access"]) {
    const text = "Should I continue and " + topic + "?"
    const answer = await route(text, { decide: ["continue"], person: [] }, async () => "C")
    assert.equal(answer, "person", text)
  }
  assert.equal(rules("Can I use a helper?", { decide: ["helper"], person: ["helper"] }), "person")
  assert.equal(rules("A or B?", { decide: ["a or b"], person: [] }), "decide")
  assert.equal(await route("Continue?", settings, async () => "go for it"), "person")
  assert.equal(await route("Continue?", settings, async () => { throw Error() }), "person")
})

test("a batch can delegate, check once and defer multiple decisions", async () => {
  const run = make()
  let count = 0
  run.services.check = async () => { count++; return bad }
  const replies = await run.answer([
    { question: "Continue?" }, { question: "Did the examples pass?" }, { question: "Is it green?" },
    { question: "How about the simpler choice?", options: [{ label: "Drop it", description: "Delete data" }] },
    { question: "May I send the report?" }, { question: "May I send the report?" }
  ])
  assert.equal(count, 1)
  assert.match(replies[0], /Yours/)
  assert.match(replies[1], /expected 3/)
  assert.match(replies[2], /expected 3/)
  assert.match(replies[3], /Reserved/)
  assert.equal(run.open.size, 2)
  assert.equal(run.decisions.size, 3)
  assert.match(run.summary("Waiting"), /Needs you[\s\S]*simpler[\s\S]*report[\s\S]*Decided/)
})

test("plain offers, contextual risk, multiple questions, no questions in code", async () => {
  assert.deepEqual(questions("Shall I go on? Should we publish?"), ["Shall I go on?", "Should we publish?"])
  assert.deepEqual(questions("Done.\n\x60\x60\x60js\nx ? y : z\n\x60\x60\x60"), [])
  const run = make()
  assert.match((await run.idle("I can continue if you want.")).continue!, /Yours/)
  assert.match((await run.idle("The next step is to publish.\nShall I continue?")).continue!, /Reserved/)
  assert.equal(run.open.size, 1)
})

test("a tool check never certifies a later edit, even an overlapping edit", async () => {
  const run = make()
  const replies = await run.answer([{ question: "Did all examples pass?" }])
  assert.match(replies[0], /exit 0/)
  run.edits++
  let calls = 0
  run.services.check = async () => {
    if (++calls > 1) return bad
    run.edits++
    return ok
  }
  assert.match((await run.idle("Done.")).continue!, /wrong/)
  assert.equal(calls, 2)
  run.services.check = async () => ok
  assert.deepEqual(await run.idle("Ready"), { stop: "Check passed" })
})

test("a real question leaves time for independent work, a genuine block keeps its failure", async () => {
  const run = make()
  run.services.check = async () => bad
  assert.match((await run.idle("What severity should we use?")).continue!, /Reserved/)
  assert.match((await run.idle("Giving up")).continue!, /wrong/)
  assert.match((await run.idle("BLOCKED on the severity decision")).stop!, /still fails/)
})

test("noise and irrelevant edits do not reset the failure counter", async () => {
  const run = make()
  run.services.check = async () => ({ ...bad, output: bad.output + " after " + run.edits + "ms" })
  await run.idle("Done")
  run.edits++
  await run.idle("Done")
  run.edits++
  assert.match((await run.idle("Done")).stop!, /three/)
  assert.notEqual(failure(bad), failure({ code: 1, output: "wrong: expected 3, got 5" }))
})

test("default configuration, missing check and unsafe command input", async t => {
  const dir = mkdtempSync(join(tmpdir(), "policy-"))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const run = new Run("work", config(dir), { check: async () => assert.fail() })
  assert.match((await run.idle("Done.")).stop!, /Unverified/)
  writeFileSync(join(dir, "package.json"), '{"scripts":{"test":"node --test"}}')
  assert.equal(config(dir).check, "npm test")
  writeFileSync(join(dir, "autopilot.json"), '{"seconds":-1}')
  assert.throws(() => config(dir))
  for (const s of ["npm test && deploy", "sh -c x", "rm foo", "node -e code", "npm publish", "cat ../.env"])
    assert.throws(() => argv(s))
  assert.deepEqual(argv("lox try rules/post.py"), ["lox", "try", "rules/post.py"])
})

test("output is bounded, common credentials and terminal controls are scrubbed", async t => {
  const dir = mkdtempSync(join(tmpdir(), "check-"))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  writeFileSync(join(dir, "test.mjs"), 'console.log("x".repeat(10000)); console.error("wrong: end");process.exitCode=2')
  const r = await runCheck(dir, "node test.mjs", new AbortController().signal)
  assert.equal(r.code, 2)
  assert(r.output.length < 6100)
  assert.match(r.output, /wrong: end/)
  assert(!clean("\x1b[33mpassword=hunter2").includes("hunter2"))
})
