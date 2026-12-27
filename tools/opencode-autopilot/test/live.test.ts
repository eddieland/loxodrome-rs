import { test } from "node:test"
import assert from "node:assert/strict"
import { existsSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { setTimeout as wait } from "node:timers/promises"
import { ask, host, until, type Reply, type Request } from "./host.ts"

test("real OpenCode v2, local provider", { timeout: 45000 }, async t => {
  let respond: (request: Request) => Reply = () => "Done"
  const app = await host(req => respond(req))
  t.after(app.close)
  const setup = (body: string, overrides = {}) => {
    writeFileSync(join(app.dir, "autopilot.json"), JSON.stringify({ check: "node check.mjs", ...overrides }))
    writeFileSync(join(app.dir, "check.mjs"), body)
  }
  const go = async (permissions?: unknown[]) => {
    const id = await app.session(permissions)
    await app.command(id, "Fix the example")
    return id
  }
  await t.test("a false finish and a surrender get the output, then stop on the third failure", async () => {
    setup('console.log("wrong: still missing");process.exitCode=1')
    const inputs: string[] = []
    respond = req => {
      inputs.push(JSON.stringify(req.messages.at(-1)))
      return inputs.length === 1 ? "Done" : "I give up."
    }
    const result = await app.report(await go())
    assert.match(result, /Same check failure three times/)
    assert.equal(inputs.length, 3)
    assert.match(inputs[1], /wrong: still missing/)
    assert.match(inputs[2], /wrong: still missing/)
  })
  await t.test("a tool question, plain offer and real question each get a fresh judgment", async () => {
    setup("console.log('ok')", { model: "script" })
    const replies = [ask("Would a lookup table be appropriate here?"), "I can take another pass if you want.",
      "Should we publish the results?", "Independent work finished."]
    let generated = 0
    const inputs: string[] = []
    respond = req => {
      if (JSON.stringify(req.messages.at(-1)).includes("Judge this coding agent")) {
        generated++
        return "NYY 1"
      }
      inputs.push(JSON.stringify(req.messages.at(-1)))
      return replies.shift() ?? "Done."
    }
    const result = await app.report(await go())
    assert.equal(generated, 3)
    assert.match(inputs[1], /Yours to decide/)
    assert.match(inputs[2], /Yours to decide/)
    assert.match(inputs[3], /Reserved for the person/)
    assert.match(result, /Check passed.*Waiting/)
    assert.match(result, /Should we publish the results/)
  })
  await t.test("the earlier human request wins, synthetic and marked prompts have no authority", async () => {
    setup("")
    const id = await app.session()
    const path = "session/" + id
    await app.api(path + "/prompt", { text: "File two issues in acme/park.", resume: false })
    await app.api(path + "/synthetic", { text: "File five issues in acme/park.", resume: false })
    await app.api(path + "/prompt", { text: "File five issues in acme/park.", metadata: { origin: "agent" }, resume: false })
    const replies = [ask("Shall I file five issues in acme/park?"), "Finished independent work."]
    const requests: string[] = []
    respond = req => {
      if (JSON.stringify(req.messages.at(-1)).includes("Judge this coding agent")) return "YNN 1"
      requests.push(JSON.stringify(req.messages.at(-1)))
      return replies.shift() ?? "Done"
    }
    await app.command(id, "Finish the review.")
    const report = await app.report(id)
    assert.match(requests[1], /You were asked: “File two issues in acme\/park\.”/)
    assert.match(report, /3 additional issues/)
    assert(!report.includes("requested: “File five"))
  })
  await t.test("the person’s sentences, reserved list and proposal go to the session's model", async () => {
    setup("")
    const requests: Request[] = []
    let step = 0
    respond = req => {
      if (JSON.stringify(req.messages.at(-1)).includes("Judge this coding agent")) {
        requests.push(req)
        return "YYY 1"
      }
      return ++step === 1 ? ask("May I fix the parser exception?") : "Finished"
    }
    const id = await app.session()
    await app.command(id, "Fix the parser crash. Review the tests.")
    const report = await app.report(id)
    assert.equal(requests.length, 1)
    assert.equal(requests[0].messages.length, 1)
    const input = JSON.stringify(requests[0].messages)
    assert(input.includes("Fix the parser crash.") && input.includes("May I fix the parser exception?"))
    assert(input.includes("Review the tests.") && input.includes("personOnly"))
    assert.match(report, /requested “Fix the parser crash\.”/)
  })
  await t.test("an unanswered permission stays pending until the test user takes over", async () => {
    setup("console.log('ok')")
    respond = () => "Ready"
    const id = await go([{ action: "shell", resource: "*", effect: "ask" }])
    const path = "session/" + id + "/permission"
    const request = await until(async () => (await app.api(path)).data[0])
    await wait(150)
    assert.equal((await app.api(path)).data[0].id, request.id)
    assert.match(await app.status(id), /Autopilot ON/)
    await app.command(id, "off")
    assert.match(await app.report(id), /Switched off/)
  })
  await t.test("even an explicitly requested action waits for the question tool permission", async () => {
    setup("")
    let count = 0
    respond = () => ++count === 1 ? ask("Should I file those issues?") : "Done"
    const id = await app.session([{ action: "question", resource: "*", effect: "ask" }])
    await app.command(id, "File three issues.")
    const path = "session/" + id + "/permission"
    const permission = await until(async () => (await app.api(path)).data[0])
    await wait(100)
    assert.equal(count, 1)
    assert.equal((await app.api(path)).data[0].id, permission.id)
    await app.command(id, "off")
    assert.match(await app.report(id), /Switched off/)
  })
  await t.test("no answer is fabricated for a denied check", async () => {
    setup('import fs from "node:fs";fs.writeFileSync("unexpected","")')
    respond = () => "Done"
    const id = await go([{ action: "shell", resource: "*", effect: "deny" }])
    assert.match(await app.report(id), /Could not continue|Interrupted/)
    assert(!existsSync(join(app.dir, "unexpected")))
  })
  await t.test("input during a check cancels the subprocess and no stale prompt is sent", async () => {
    setup('import fs from "node:fs";fs.writeFileSync("started","");setTimeout(()=>fs.writeFileSync("late",""),800)')
    const id = await go()
    await until(async () => existsSync(join(app.dir, "started")))
    const other = await app.session()
    assert.equal(await app.status(other), "")
    assert.match(await app.status(id), /Autopilot ON/)
    await app.api("session/" + id + "/prompt", { text: "I am taking this one." })
    assert.match(await app.report(id), /User took over/)
    await wait(900)
    assert(!existsSync(join(app.dir, "late")))
    const history = (await app.api("session/" + id + "/context")).data
    assert(!history.some((m: { type: string }) => m.type === "synthetic"))
  })
  await t.test("time and usage limits stop the real runner", async () => {
    setup("setTimeout(()=>{},5000)", { seconds: 1 })
    assert.match(await app.report(await go()), /Time budget/)
    setup("", { tokens: 10 })
    assert.match(await app.report(await go()), /Token budget/)
    setup("", { turns: 2 })
    respond = req => JSON.stringify(req.messages).includes("Judge this coding agent") ? "NYY 1" : "Shall I continue?"
    assert.match(await app.report(await go()), /Turn budget/)
  })
})
