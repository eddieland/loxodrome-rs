// Run this separately from the quick tests. No credentials or network providers.
import assert from "node:assert/strict"
import { execFile } from "node:child_process"
import { readFileSync } from "node:fs"
import { join } from "node:path"
import { promisify } from "node:util"
import { host } from "./host.ts"

const sent: string[] = []
const app = await host(req => {
  assert.equal(req.messages.length, 1)
  sent.push(String(req.messages[0].content))
  return JSON.stringify({ person: true, asked: false, check: false, decide: false })
})
try {
  const { stdout } = await promisify(execFile)(process.execPath, ["test/replay.ts", "local/script"], {
    env: {
      HOME: app.home, PATH: process.env.PATH, XDG_CONFIG_HOME: join(app.home, ".config"),
      OPENCODE_DISABLE_MODELS_FETCH: "true", OPENCODE_DISABLE_AUTOUPDATE: "true",
      NO_PROXY: "localhost,127.0.0.1"
    },
    timeout: 90000
  })
  assert.match(stdout, /\n0 failed or timed out/)
  const prompts = readFileSync("test/requests.jsonl", "utf8").trim().split("\n").map(s => JSON.parse(s).text.prompt)
  assert.equal(sent.length, 90)
  assert.deepEqual(sent.sort(), prompts.sort())
  console.log("All 90 chat requests matched the recording. Scripted reply always chose person.")
} finally {
  await app.close()
}
