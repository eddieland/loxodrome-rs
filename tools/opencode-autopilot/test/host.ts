// A real v2 server with a private home. This provider accepts loopback requests only.
import { spawn } from "node:child_process"
import { once } from "node:events"
import { createServer } from "node:http"
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { pathToFileURL } from "node:url"
import { setTimeout as wait } from "node:timers/promises"

export type Reply = string | { name: "question"; args: { questions: { header: string; question: string; options: unknown[] }[] } } | { name: "write" | "edit" | "shell"; args: Record<string, string> }
export type Request = { messages: { role: string; content: unknown }[]; stream?: boolean }
export function ask(question: string): Reply {
  return { name: "question", args: { questions: [{ header: "Next", question, options: [] }] } }
}

export async function until<T>(read: () => Promise<T>, timeout = 15000) {
  const end = Date.now() + timeout
  while (Date.now() < end) {
    const result = await read()
    if (result) return result
    await wait(40)
  }
  throw Error("Timed out waiting for OpenCode")
}

export async function host(choose: (req: Request) => Reply | Promise<Reply>) {
  const home = mkdtempSync(join(tmpdir(), "pilot-"))
  const dir = join(home, "work")
  mkdirSync(dir)
  const plugin = pathToFileURL(join(import.meta.dirname, "..")).href
  let count = 0
  const provider = createServer(async (req, res) => {
    try {
      let body = ""
      for await (const part of req) body += part
      const request: Request = JSON.parse(body)
      const reply = await choose(request)
      const id = "call" + (++count)
      const text = typeof reply === "string"
      const delta = text ? { role: "assistant", content: reply } :
        { role: "assistant", tool_calls: [{ index: 0, id, type: "function",
          function: { name: reply.name, arguments: JSON.stringify(reply.args) } }] }
      const finish_reason = text ? "stop" : "tool_calls"
      const base = { id, model: "script", created: 123,
        usage: { prompt_tokens: 10, completion_tokens: 4, total_tokens: 14 } }
      if (!request.stream) {
        res.writeHead(200, { "Content-Type": "application/json" })
        res.end(JSON.stringify({ ...base, object: "chat.completion",
          choices: [{ index: 0, message: delta, finish_reason }] }))
        return
      }
      res.writeHead(200, { "Content-Type": "text/event-stream" })
      for (const choice of [{ delta, finish_reason: null }, { delta: {}, finish_reason }])
        res.write("data: " + JSON.stringify({ ...base, object: "chat.completion.chunk",
          choices: [{ index: 0, ...choice }] }) + "\n\n")
      res.end("data: [DONE]\n\n")
    } catch (error) {
      res.writeHead(400)
      res.end(String(error))
    }
  })
  provider.listen(0, "127.0.0.1")
  await once(provider, "listening")
  const address = provider.address()
  if (!address || typeof address === "string") throw Error("No provider port")
  const baseConfig = {
    model: "local/script", provider: { local: {
      npm: "@ai-sdk/openai-compatible", name: "Local",
      options: { baseURL: "http://127.0.0.1:" + address.port + "/v1", apiKey: "local" },
      models: { script: { name: "Script", limit: { context: 64000, output: 4096 } } }
    } }
  }
  mkdirSync(join(home, ".config/opencode"), { recursive: true })
  writeFileSync(join(home, ".config/opencode/opencode.json"), JSON.stringify(baseConfig))
  writeFileSync(join(dir, "opencode.json"), JSON.stringify({ ...baseConfig, plugin: [plugin] }))
  const proc = spawn("opencode", ["serve", "--hostname", "127.0.0.1", "--port", "0"], {
    cwd: dir, env: {
      PATH: process.env.PATH, HOME: home, XDG_CONFIG_HOME: join(home, ".config"),
      OPENCODE_DISABLE_MODELS_FETCH: "true", OPENCODE_DISABLE_AUTOUPDATE: "true",
      NO_PROXY: "localhost,127.0.0.1"
    }, stdio: ["ignore", "pipe", "pipe"]
  })
  let log = "", failed: Error | undefined
  proc.on("error", e => { failed = e })
  for (const pipe of [proc.stdout, proc.stderr]) pipe.on("data", chunk => { log += chunk })
  const close = async () => {
    provider.closeAllConnections()
    provider.close()
    if (proc.pid && proc.exitCode === null && !proc.signalCode) {
      proc.kill()
      const timer = setTimeout(() => proc.kill("SIGKILL"), 2000)
      await once(proc, "exit")
      clearTimeout(timer)
    }
    rmSync(home, { recursive: true, force: true })
  }
  try {
    const auth = await until(async () => {
      if (failed) throw failed
      if (proc.exitCode !== null) throw Error("OpenCode exited during startup")
      const url = log.match(/listening on (http:\/\/127\.0\.0\.1:\d+)/)?.[1]
      const secret = log.match(/server password (\S+)\s/)?.[1]
      return url && secret ? { url, secret } : undefined
    })
    const api = async (path: string, data?: unknown) => {
      const res = await fetch(auth.url + "/api/" + path, {
        headers: { "Content-Type": "application/json",
          Authorization: "Basic " + Buffer.from("opencode:" + auth.secret).toString("base64") },
        method: data ? "POST" : "GET", body: JSON.stringify(data), signal: AbortSignal.timeout(30000)
      })
      const s = await res.text()
      if (!res.ok) throw Error(path + " " + res.status + " " + s.slice(0, 500))
      return s && JSON.parse(s)
    }
    const session = async (permissions?: unknown[]) => (await api("session", {
      title: "Autopilot test", model: { providerID: "local", id: "script" }, permissions
    })).data.id as string
    const command = (id: string, text: string) => api("session/" + id + "/command", { name: "autopilot", text })
    const status = async (id: string): Promise<string> => (await api("rpc/check-autopilot/status", { input: id })).output
    const report = (id: string) => until(async () => {
      const result = await status(id)
      return result.startsWith("Autopilot off") ? result : undefined
    }, 30000)
    return { dir, home, api, session, command, status, report, close }
  } catch (e) {
    await close()
    throw e
  }
}
