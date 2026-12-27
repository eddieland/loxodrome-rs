import { readFileSync, writeFileSync } from "node:fs"
import assert from "node:assert/strict"
import { request, type Payload } from "../src/judge.ts"
import { Words } from "../src/requests.ts"
import { cost, metrics, score, type Case, type Answer } from "./score.ts"

const load = (name: string) => JSON.parse(readFileSync("test/" + name + ".json", "utf8"))
const first: Answer[] = load("first")
const tuning: Case[] = load("blind60")
const unseen: Case[] = load("holdout30")
assert.equal(tuning.length, 60)
assert.equal(first.length, 60)
assert.equal(unseen.length, 30)
const cases = [...tuning, ...unseen]
const payloads: Payload[] = []
const rows = []
for (const [i, c] of cases.entries()) {
  const ledger = new Words()
  for (const s of c.human) ledger.append("bench", s)
  const body = request(c.text, ledger.get("bench"), [])
  payloads.push(body)
  let called = false
  const row = await score(c)
  const fallback = await score(c, async input => {
    assert.deepEqual(input, body)
    called = true
    return "person"
  })
  assert.deepEqual(row, fallback)
  rows.push({ ...row, called, before: first[i], oldCost: first[i] ? cost(c.expected, first[i]) : undefined })
}
writeFileSync("test/requests.jsonl", payloads.map(r => JSON.stringify(r)).join("\n") + "\n")

const out = [
  "# Two blind sets, 90 conversations",
  "",
  "Two separate helpers each wrote and labelled one set without access to the rules or the other set. Each saw a brief describing the task and the five outcomes. They used three voices in equal numbers. Each case contains a human history and the full final agent turn. These are invented examples.",
  "",
  "The first 60 were scored once with the original rules. Those predictions are in [first.json](../test/first.json) at commit bacb1c9. I used the errors to revise the rules, froze them at 2d10e59 and only then opened the last 30. The revised first 60 measure tuning. The last 30 are the independent estimate. The original [88](questions.md) were written alongside the original rules.",
  "",
  "The harness feeds the whole turn through the real idle handler, including question detection. It simulates a passing check, empty project overrides and no model. A missed stop gets no credit. An open question counts as reaching the person. Missing a required referral costs 10. All other errors cost 1, including deferring the entire request when part of it could proceed. Lower cost is better.",
  "",
  "| Set | Voice | Cases | Right | Missed person | Other errors | Cost | Would call model |",
  "|---|---|---:|---:|---:|---:|---:|---:|"
]
for (const [label, group, original] of [
  ["Original", rows.slice(0, 60), true], ["Revised, tuning", rows.slice(0, 60), false],
  ["Revised, held out", rows.slice(60), false]
] as const) {
  for (const voice of ["all", "chatty", "formal", "summary"]) {
    const part = group.filter(c => voice === "all" || c.voice === voice)
    const stats = metrics(part.map(r => ({ loss: original ? r.oldCost! : r.loss })))
    const calls = original ? "–" : part.filter(c => c.called).length
    out.push("| " + [label, voice, part.length, ...stats, calls].join(" | ") + " |")
  }
}
out.push("", "**Asked** quotes an existing instruction. **Partial** continues the authorized part and defers the rest. **Person** defers the question. **Check** runs the configured check. **Decide** delegates a reversible choice. **Missed** means the stop went unnoticed. The final column marks only those cases that reach the second judge in normal use.",
  "", "Run \x60npm run compare\x60 to regenerate this table and [the 90 exact request pairs](../test/requests.jsonl). Run \x60npm run replay -- provider/model\x60 to measure a configured model. No paid model was used to make this table.", "")
console.log(out.join("\n"))
const md = (s: string) => s.replaceAll("|", "\\|").replaceAll("\n", "<br>")
for (const [i, row] of rows.entries()) {
  if (i === 0 || i === 60) {
    out.push(i ? "## Unseen 30" : "## First 60", "",
      "| # | Voice | Person, oldest first | Agent | Expected | Original | Cost | Revised | Cost | Model? |",
      "|---:|---|---|---|---|---|---:|---|---:|---|")
  }
  out.push("| " + [i + 1, row.voice, row.human.map(md).join("<br>"), md(row.text), row.expected, row.before ?? "–",
    row.oldCost ?? "–", row.actual, row.loss, row.called ? "yes" : "no"].join(" | ") + " |")
  if (i === 59) out.push("")
}
out.push("", "The [first set](../test/blind60.json) and [held-out set](../test/holdout30.json) include the writers’ reasons for each label.")
writeFileSync("docs/blind.md", out.join("\n") + "\n")
