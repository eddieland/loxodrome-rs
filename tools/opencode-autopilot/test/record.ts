import { readFileSync, writeFileSync } from "node:fs"
import { Words } from "../src/requests.ts"
import { request } from "../src/prompt.ts"
import { questions } from "../src/classify.ts"
import type { Case } from "./score.ts"

export function sentences(c: Case) {
  const ledger = new Words()
  for (const turn of c.human) ledger.append("bench", turn)
  return ledger.get("bench")
}
export const policy = { person: [], decide: [], check: "npm test" }
export function cases(files: string[]): Case[] {
  return files.flatMap(file => JSON.parse(readFileSync("test/" + file + ".json", "utf8")))
}
export function record(rows: Case[], name: string) {
  writeFileSync("test/" + name + ".jsonl", rows.map(c => {
    const q = questions(c.text)[0] ?? c.text
    return JSON.stringify(request(q, sentences(c), policy, c.text))
  }).join("\n") + "\n")
}
