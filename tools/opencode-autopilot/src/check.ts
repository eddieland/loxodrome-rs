import { spawn } from "node:child_process"
import { existsSync, readFileSync } from "node:fs"
import { join } from "node:path"
import { protectedTopic } from "./classify.ts"

export type Config = {
  check?: string
  decide: string[]
  person: string[]
  model: string | false
  turns: number
  seconds: number
  tokens: number
}

function read(dir: string, file: string) {
  try {
    return JSON.parse(readFileSync(join(dir, file), "utf8"))
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code !== "ENOENT") throw e
  }
}

export function config(dir: string): Config {
  const raw = read(dir, "autopilot.json")
  if (raw !== undefined && (!raw || typeof raw !== "object" || Array.isArray(raw)))
    throw Error("Expected a JSON object in autopilot.json")
  const opts = raw ?? {}
  const defaults: Config = { decide: [], person: [], model: "session", turns: 20, seconds: 600, tokens: 100000 }
  for (const key of Object.keys(opts)) {
    if (![...Object.keys(defaults), "check"].includes(key)) throw Error("Unknown autopilot setting " + key)
  }
  const cfg: Config = { ...defaults, ...opts }
  for (const list of [cfg.person, cfg.decide]) {
    if (!Array.isArray(list) || list.some(p => typeof p !== "string" || !p.trim()))
      throw Error("Use arrays of non-empty phrases for person and decide")
  }
  for (const limit of [cfg.seconds, cfg.turns, cfg.tokens]) {
    if (!Number.isSafeInteger(limit) || limit <= 0 || limit > 2_000_000) throw Error("Invalid autopilot budget")
  }
  if (cfg.model !== false && (typeof cfg.model !== "string" || !cfg.model.trim()))
    throw Error("Use a same-provider model ID, session or false")
  if (cfg.check === undefined) {
    if (read(dir, "package.json")?.scripts?.test) cfg.check = "npm test"
    else if (existsSync(join(dir, "Cargo.toml"))) cfg.check = "cargo test"
    else if (existsSync(join(dir, "go.mod"))) cfg.check = "go test ./..."
    else if (existsSync(join(dir, "pytest.ini"))) cfg.check = "python3 -m pytest"
  }
  if (cfg.check !== undefined) argv(cfg.check)
  return cfg
}

// The project is trusted like its build scripts. Never interpolate model output into a command.
export function argv(command: string) {
  if (typeof command !== "string" || !/^[\w-]+(?: [\w./=:,+-]+)*$/.test(command) ||
      /(^|[ =/])\.\.([ /]|$)|[ =]\/|^(?:bash|sh|zsh|cmd|powershell|pwsh|env|eval|curl|wget|git|gh|ssh|scp|rsync|npx)\b| (?:-c|-e|--eval)\b/i.test(command) ||
      protectedTopic(command)) throw Error("Expected a simple local, non-destructive check in autopilot.json")
  return command.split(" ")
}

export type Result = { code: number; output: string }

export function clean(s: string) {
  return s.replace(/\x1b\[[0-9;]*[a-z]/gi, "").replace(/[\x00-\x08\x0b-\x1f\x7f]/g, "")
    .replace(/((?:password|secret|token|api[_-]?key)\s*[:=]\s*|bearer\s+)\S+/gi, "$1[redacted]")
}

export function runCheck(dir: string, command: string, signal: AbortSignal): Promise<Result> {
  const [bin, ...args] = argv(command)
  signal.throwIfAborted()
  return new Promise((resolve, reject) => {
    const group = process.platform !== "win32"
    const child = spawn(bin, args, { cwd: dir, shell: false, detached: group, stdio: ["ignore", "pipe", "pipe"] })
    let head = "", tail = "", total = 0
    const capture = (s: string) => {
      total += s.length
      head = (head + s).slice(0, 2000)
      tail = (tail + s).slice(-4000)
    }
    for (const stream of [child.stdout, child.stderr]) stream.setEncoding("utf8").on("data", capture)
    const kill = () => {
      if (!child.pid) return
      try {
        if (group) process.kill(-child.pid, "SIGKILL")
        else child.kill("SIGKILL")
      } catch { /* already stopped */ }
    }
    signal.addEventListener("abort", kill, { once: true })
    child.once("error", reject)
    child.once("close", code => {
      signal.removeEventListener("abort", kill)
      if (signal.aborted || code === null) return reject(Error("Check interrupted"))
      const output = total <= 4000 ? tail : total <= 6000 ? head.slice(0, total - 4000) + tail : head + "\n…\n" + tail
      resolve({ code, output: clean(output).trim() })
    })
  })
}

export function failure(result: Result) {
  // Edits and timestamps aren't progress. A different diagnostic or observed value is.
  const body = result.output.replace(/\b\d{4}-\d\d-\d\dT\S+|\b\d+(\.\d+)?\s*(ms|s|seconds?)\b|:\d+:\d+\b/gi, "#")
  const lines = body.split("\n").filter(line => /\b(error|wrong|fail\w*|expected|actual|assert\w*|got)\b/i.test(line))
  return result.code + " " + (lines.length ? lines.join(" ") : body).replace(/\s+/g, " ").trim()
}
