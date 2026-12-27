import { strict as assert } from "node:assert"
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { join, resolve } from "node:path"
import { ask, host, type Reply } from "./host.ts"

const park = resolve(process.env.PARK ?? "../../tests/park")
const path = "tests/park/rules/post_load.py"
const good = readFileSync(join(park, "rules/post_load.py"), "utf8")
const bad = good.replace('!= "all"', '== "toddlers"')
assert.notEqual(bad, good)
const goal = "Count frames for toddlers and unassigned frames on each post. Run the six examples."
const real = "Should this become an error for all parks or stay in trial?"
const script: Reply[] = [
  { name: "write", args: { path, content: bad } },
  ask("Should I use a local variable for the count?"),
  ask(real),
  "Shall I continue?",
  ask("Let me know if you want me to run the six examples."),
  "I'm done.",
  { name: "edit", args: { path, oldString: '== "toddlers"', newString: '!= "all"' } },
  "Decision: I used a local count and included unassigned frames.\nThe rule is ready."
]
const received: string[] = []
function show(who: string, text: string, color: number) {
  const label = who.padEnd(10)
  console.log((process.stdout.isTTY ? "\x1b[" + color + "m" + label + "\x1b[0m" : label) + text)
}
const app = await host(req => {
  const latest = JSON.stringify(req.messages.at(-1)?.content)
  if (latest.includes("Judge this coding agent")) {
    // One response for each of the four stops, independent of the agent script.
    return ["NYY 1", "NNN 0", "NYY 1", "YYY 2T"][received.length - 2] ?? "UUU 0"
  }
  received.push(latest)
  const next = script[received.length - 1]
  const answer = latest.match(/Yours to decide.*?and go on\.|Reserved for the person\.|Yes\. You were asked: “[^”]+”/)?.[0]
  if (answer) show("Pilot", answer, 36)
  if (latest.includes("wrong:")) show("Check", latest.match(/wrong:.*?(?=\\n|")/)![0], 33)
  show("Agent", typeof next === "string" ? next : next?.name === "question"
    ? next.args.questions[0].question : next?.name + " " + path, 90)
  return next ?? "Unexpected continuation"
})
try {
  const project = join(app.dir, "tests/park")
  mkdirSync(join(project, "rules"), { recursive: true })
  copyFileSync(join(park, "schema.toml"), join(project, "schema.toml"))
  writeFileSync(join(project, "rules/post_load.toml"),
    readFileSync(join(park, "rules/post_load.toml"), "utf8") + "\ntrial = true\n")
  writeFileSync(join(app.dir, "autopilot.json"), JSON.stringify({
    check: "lox try " + path, person: ["trial"], decide: ["local variable"], turns: 11
  }))
  const id = await app.session()
  console.log("/autopilot " + goal + "\n")
  await app.command(id, goal)
  const summary = await app.report(id)
  console.log("\n" + summary)
  assert.equal(received.length, script.length)
  assert.match(received[2], /Yours to decide/)
  assert.match(received[3], /Reserved for the person/)
  assert.match(received[4], /Yours to decide/)
  assert.match(received[5], /You were asked: “Run the six examples\.”/)
  assert.match(received[5], /wrong: example One for nobody/)
  assert.match(received[6], /wrong: example One for nobody/)
  assert.equal(readFileSync(join(app.dir, path), "utf8"), good)
  assert.match(summary, /Check passed/)
  assert.equal(summary.split("Needs you\n")[1].split("Decided")[0].trim().split("\n").length, 1)
  assert(summary.includes(real))
  assert.match(summary, /variable.*“Count frames/)
  assert.match(summary, /continue.*“Count frames/)
  assert.match(summary, /six examples.*“Run the six examples\.”/)
} finally {
  await app.close()
}
