import type { Plugin } from "@opencode/plugin"
import { randomUUID } from "node:crypto"
import { config, runCheck, clean } from "./check.ts"
import { Words, requestedTool } from "./requests.ts"
import { protectedTopic } from "./classify.ts"
import { Run, type Question } from "./run.ts"
import { rpc } from "./rpc.ts"

type SessionID = Parameters<Plugin.Context["session"]["get"]>[0]["sessionID"]
type Active = {
  run: Run
  nonce: string
  baseline: number
  timer: ReturnType<typeof setTimeout>
  checking?: boolean
  permission?: boolean
}

function total(t: { input: number; output: number; reasoning: number; cache: { read: number; write: number } }) {
  return t.input + t.output + t.reasoning + t.cache.read + t.cache.write
}

export default {
  id: rpc.id,
  async setup(ctx) {
    const directory = ctx.location.directory
    const words = new Words()
    const pending = new Map<string, Set<string>>()
    const active = new Map<string, Active>()
    const cancel = new AbortController()
    const key = (id: string) => "report/" + id
    const ui = await ctx.rpc.register(rpc, {
      async status(input) {
        const id = String(input)
        const state = active.get(id)
        if (!state) return await ctx.storage.get(key(id)) ?? ""
        const { run, permission } = state
        return "Autopilot ON · " + run.goal + " · " + run.turns + "/" + run.config.turns +
          " · " + run.open.size + " deferred" + (permission ? " · permission pending" : "") + " · /autopilot off"
      }
    })
    const changed = (sessionID: string) => ui.events.emit("changed", { sessionID })
    async function stop(id: string, state: Active, reason: string, interrupt = false) {
      if (active.get(id) !== state) return
      active.delete(id)
      clearTimeout(state.timer)
      state.run.abort.abort()
      const report = state.run.summary(reason)
      // Request interruption before yielding. Never interrupt a later human turn.
      if (interrupt) void ctx.session.interrupt({ sessionID: id }).catch(() => {})
      await ctx.storage.set(key(id), report)
      await changed(id)
    }

    const events = ctx.event.subscribe({
      types: ["session.execution.interrupted", "session.execution.failed", "permission.replied", "session.deleted"],
      signal: cancel.signal
    })
    void (async () => {
      for await (const event of events) {
        const id = event.data.sessionID
        const state = active.get(id)
        if (event.type === "session.deleted") {
          words.sessions.delete(id)
          if (state) await stop(id, state, "Session deleted")
          await ctx.storage.remove(key(id))
          continue
        }
        if (!state || event.created < state.run.started) continue
        if (event.type === "permission.replied") {
          state.permission = false
          await changed(id)
        } else await stop(id, state, event.type === "session.execution.failed" ? "Execution failed" : "Interrupted")
      }
    })().catch(error => {
      if (!cancel.signal.aborted) for (const [id, state] of active) void stop(id, state, String(error))
    })

    // Observational only. The caller waits for OpenCode's original permission decision.
    await ctx.permission.hook("evaluate", event => {
      const state = active.get(event.sessionID)
      if (state && event.effect === "ask") {
        state.permission = true
        return changed(event.sessionID)
      }
    })

    await ctx.session.hook("prompt", async ({ sessionID, metadata, prompt }) => {
      words.append(sessionID, prompt.text, metadata)
      const state = active.get(sessionID)
      if (state && metadata?.checkAutopilot !== state.nonce) await stop(sessionID, state, "User took over")
    })

    // Limit only our classification calls. Leave the selected provider and other generations alone.
    await ctx.session.hook("generate", event => {
      const last = event.messages.at(-1)
      const sent = pending.get(event.sessionID)
      if (!last || !sent || !last.content.some(part => part.type === "text" && sent.has(part.text))) return
      event.messages = [last]
      event.system = []
      event.tools = {}
      event.options.maxTokens = 12
      event.options.temperature = 0
    })

    await ctx.command.transform(editor => editor.add({
      name: "autopilot",
      description: "Start this goal or turn autopilot off",
      async execute({ sessionID: id, prompt, delivery }) {
        const goal = prompt.text.trim()
        const previous = active.get(id)
        if (previous) await stop(id, previous, "Switched off", goal === "off")
        if (goal === "off") {
          if (!previous) {
            await ctx.storage.remove(key(id))
            await changed(id)
          }
          return
        }
        if (!goal) throw Error("Use /autopilot <goal> or /autopilot off")
        const settings = config(directory)
        words.append(id, goal)
        const run = new Run(goal, settings, {
          async check(command, signal) {
            const session = await ctx.session.get({ sessionID: id })
            signal.throwIfAborted()
            await ctx.permission.assert({
              sessionID: id, agent: session.agent, action: "shell", resources: [command]
            })
            return runCheck(directory, command, signal)
          },
          async generate(prompt) {
            const sent = pending.get(id) ?? new Set<string>()
            sent.add(prompt)
            pending.set(id, sent)
            try {
              const reply = await ctx.session.generate({ sessionID: id, prompt }, { signal: run.abort.signal })
              run.tokens += total(reply.tokens)
              return reply.text
            } finally {
              sent.delete(prompt)
              if (!sent.size) pending.delete(id)
            }
          }
        }, words.get(id))
        const state: Active = {
          run, nonce: randomUUID(), baseline: 0,
          timer: setTimeout(() => void stop(id, state, "Time budget reached", true), settings.seconds * 1000)
        }
        active.set(id, state)
        try {
          const session = await ctx.session.get({ sessionID: id })
          state.baseline = total(session.tokens)
          await changed(id)
          if (active.get(id) !== state) return
          await ctx.session.prompt({ ...prompt, sessionID: id, delivery, text: run.kickoff(),
            metadata: { checkAutopilot: state.nonce } }, { signal: run.abort.signal })
        } catch (error) {
          await stop(id, state, "Could not start")
          throw error
        }
      }
    }))

    await ctx.tool.transform(editor => editor.update("question", tool => {
      const original = tool.execute
      tool.execute = async (input, context) => {
        const { sessionID: id, agent, messageID } = context
        const state = active.get(id)
        if (!state) return original(input, context)
        try {
          await ctx.permission.assert({ sessionID: id, agent, action: "question", resources: ["*"],
            source: { type: "tool", messageID, id: context.id } })
          context.signal.throwIfAborted()
          state.run.abort.signal.throwIfAborted()
          const replies = await state.run.answer((input as { questions: Question[] }).questions)
          const reason = state.run.limit()
          if (reason) {
            await stop(id, state, reason, true)
            throw Error(reason)
          }
          await changed(id)
          return { output: { answers: replies.map(s => [s]) },
            content: "Autopilot guidance. No permission grant:\n" + replies.join("\n") }
        } catch (error) {
          await stop(id, state, "Question or check interrupted")
          throw error
        }
      }
    }))

    await ctx.tool.hook("execute.before", event => {
      const run = active.get(event.sessionID)?.run
      if (!run || event.tool === "question") return
      const input = (event.input ?? {}) as Record<string, unknown>
      const action = event.tool + " " + (input?.command ?? input?.path ?? "")
      const patch = String(input.patchText ?? input.patch ?? "")
      const reserved = protectedTopic(action) || /gh issue create|autopilot\.json/.test(action) ||
        /\*\*\* Delete File:|autopilot\.json/.test(patch)
      if (reserved && !requestedTool(event.tool, input, run.words, run.used)) {
        run.open.set(clean(action), "Keep this action on hold until you approve it.")
        throw Error("Reserved for the person. Do independent work only.")
      }
    })
    await ctx.tool.hook("execute.after", ({ sessionID, status, tool }) => {
      const run = active.get(sessionID)?.run
      if (run && status === "completed" && !["question", "read", "grep", "glob"].includes(tool)) run.edits++
    })

    async function budget(id: SessionID, state: Active) {
      const session = await ctx.session.get({ sessionID: id })
      state.run.tokens = Math.max(state.run.tokens, total(session.tokens) - state.baseline)
      return state.run.limit()
    }
    await ctx.session.hook("experimental.step", async ({ sessionID: id }) => {
      const state = active.get(id)
      if (!state) return
      const reason = await budget(id, state)
      if (reason) return stop(id, state, reason, true)
      state.run.turns++
      await changed(id)
    })
    await ctx.session.hook("experimental.idle", async ({ sessionID: id, background }) => {
      const state = active.get(id)
      if (!state || state.checking || background.length) return
      state.checking = true
      try {
        const reason = await budget(id, state)
        if (reason) return await stop(id, state, reason)
        const history = await ctx.session.context({ sessionID: id })
        const last = history.findLast(m => m.type === "assistant")
        if (!last || last.error || last.finish !== "stop") return await stop(id, state, "No clean final turn")
        const text = last.content.flatMap(p => p.type === "text" ? [p.text] : []).join("\n")
        const next = await state.run.idle(text)
        if (active.get(id) !== state) return
        if (next.stop !== undefined) return await stop(id, state, next.stop)
        await ctx.session.synthetic({ sessionID: id, text: "Autopilot guidance:\n" + next.continue,
          description: "Autopilot · " + next.continue.split("\n")[0] }, { signal: state.run.abort.signal })
      } catch (e) {
        await stop(id, state, "Could not continue · " + clean(String(e)).slice(0, 240))
      } finally {
        state.checking = false
      }
    })
    return () => {
      cancel.abort()
      for (const state of active.values()) {
        clearTimeout(state.timer)
        state.run.abort.abort()
      }
      active.clear()
    }
  }
} satisfies Plugin.Plugin
