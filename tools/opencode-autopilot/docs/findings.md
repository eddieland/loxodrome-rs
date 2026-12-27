# What actually stops

I installed `@opencode/cli-linux-x64@2.6.7` and read the matching published
`@opencode/core` JS and `@opencode/plugin` declarations. The CLI prints
`opencode v2.6.7`. To reproduce the source references, unpack
`npm pack @opencode/core@2.6.7` and look under `package/dist/chunks`.
The paths in comments there identify the original modules.

1. **A tool call waits inside the step.** In `identity-qfejhk8g.js:30–119`
   (`tool/plugin/question.ts`), `question` asserts the `question` permission on
   `*` with the agent and tool source, then awaits `forms.ask`. Each question
   becomes a field q0, q1, etc. `identity-e9r8x2cs.js:119–163` publishes
   Form.Event.Created and settles the wait on reply or cancellation. The
   built-in success string attributes the answers to the user. Waiting for
   idle here would deadlock. Autopilot wraps just this tool, keeps its permission
   assertion and labels its own answers. Inactive sessions use the original.
2. **A text offer ends a turn.** `identity-t6svx604.js:193,526` records
   text separately from tools. A non-provider tool call normally requires
   another step. Punctuation has no role. `identity-px1bjyn8.js:218–267`
   publishes session.step.ended including finish, usage and snapshot information,
   and returns needsContinuation. In `identity-bzbybr1f.js:284–321,452–459`
   the runner reaches BetweenTurns, calls experimental.idle when there is no
   next input, then checks the inbox again. This is where a synthetic follow-up
   can keep the same execution alive. In a live trace the idle hook already
   saw “Shall I continue?” in session.context before the subscriber received
   session.text.ended. Read the completed assistant there.
3. **A false success or surrender follows the same path.** Finish “stop”
   with visible text says nothing about tests. There is no project verdict.
   Check again at the quiet boundary, even if the previous tool answer
   included a pass. Interrupted or failed executions bypass that hook.
   Observe those events separately. The built-in goal plugin
   (`identity-26peakcg.js:189–280`) already reviews turns with session.generate,
   checks for new input and nudges via session.synthetic. Its judge is a model.

# Could an existing plugin do this?

I read the published npm READMEs and used no implementation code from them.

* [@withakay/opencode-autopilot 0.4.3](https://www.npmjs.com/package/@withakay/opencode-autopilot/v/0.4.3)
  has ambient guidance, objective workers, checkpoints, verification, pause,
  digests, and duration, token, continuation and low-progress limits. It is
  close for unattended workers. Its documented limited mode denies permissions.
  Its verifyWith requires allow-all, which approves them. Neither meets the
  requirement to leave every permission to OpenCode and the person.
* [opencode-autopilot 0.5.0](https://www.npmjs.com/package/opencode-autopilot/v/0.5.0)
  by LucasSantana-Dev dispatches a backlog to sessions, tracks daily limits
  and telemetry and treats idle as completion in its documented flow. Useful
  for scheduling. A failing example can still be waiting at idle.

Neither documents a per-question choice between delegation, running the
checker and collecting decisions for one handoff. I used these two available
npm packages. I didn't inspect karma-works on GitHub.

## What the plugin trusts

The prompt hook sees the input before attachment materialization in
`identity-27dmjtn1.js:54–66`. OpenCode marks its cross-session prompts with
origin metadata in `identity-c8229vpq.js:125–149`. The ledger accepts the
literal goal and unmarked prompt text in this session. It ignores metadata,
attached files, tool results, synthetic messages, assistant history, fenced
code, quotations and several common labels for pasted text. It retains up
to 100 sentences in memory since plugin activation. It discards them on
session deletion or restart. Only the final report is stored in plugin
storage. It can include quoted sentences, so keep secrets out of prompts.

OpenCode exposes no proof of who typed an unmarked prompt. Pasted instructions
without quotation marks, another extension submitting an unmarked prompt or
an API client acting as the user can look like direct instructions. Use this
only with trusted clients and plugins. A normal new prompt stops the run.
Use another /autopilot command to start again. A restart never resumes a run.

## How the decision is made

Every detected proposal with a human history goes to the model. Plain text
is split into individual offers and questions, including lists of next
steps. A tool question includes its header and options. The input contains
the full agent turn, the proposed action, quantity phrases or an explicit
unknown, the person's numbered sentences in order, the check command and
the project's two lists. Quantities are hints. A version, step number or
duration can look like an object count. The model must resolve the object
and amount from the original text.

The judge answers three questions. Did the person ask for this act or a
separable part of it? Is the whole proposal within the current request?
Can it be undone locally without loss or external effects? The judge cites
a numbered sentence and marks the citation T when a check can directly
supply the evidence. It cannot invent a quotation. The plugin looks the
sentence up in the person's words. An uncertain answer or invalid citation
leaves the question with the person.

| Asked | Inside | Undo | Result before safety veto |
|---|---|---|---|
| Yes | Yes | Either | Quote the instruction, keep its conditions and do it once |
| Yes | No | Either | Restrict work to the quoted subset and ask about the excess |
| No | Yes | Yes | Delegate only a reversible choice within the quoted task |
| No | No | Either | Defer |
| No | Yes | No | Defer |

T additionally requires an in-scope, reversible proposal and a configured
check. Run the fixed command and give the result back. No model interprets
the exit status. A quiet completion or surrender always runs a fresh check.
The model cannot certify a pass.

The veto checks payments, permanent deletion, public release, disclosure
of secrets, later restrictions and scope expansion. Matching the wording
of a high-impact instruction can remove a veto. It cannot make the decision.
The comparison is deliberately strict, so a paraphrase may go back to the
person. An in-scope claim covering more tenants, another repository or a
different recipient can still be rejected. The previous one-to-twelve
tenant miss and five variants are covered by tests with deliberately
wrong positive answers. The project's person and decide lists are supplied
to the judge. They are guidance, not enforcement of tool access.

The built-in classifier in `identity-g49ga6fk.js:83–141` lists decision
models and calls `ctx.experimental.generate.decisions`. Autopilot searches
only the session provider. With `"model": "session"` it prefers an enabled
decision model there. If the API or a compatible model is unavailable it
uses the session's chat model via `ctx.experimental.generate.text`. A model
ID selects a model on the same provider. Both stateless endpoints use
OpenCode's base configuration. A provider configured only in a project
may be unavailable. A provider may itself be a gateway.

The native request uses three independent yes/no predicates and one
citation choice. Every probability must be at least 0.9 or at most 0.1,
with citation confidence at least 0.9. Text replies use three Y/N/U letters
and the citation. A U, malformed answer, error or 3.5-second timeout defers
the question. A failed decision call never triggers a second model call.
Set `"model": false` to defer every question and keep automatic checks.

The final report shows all answered questions with the source sentence,
plus the agent's reported decisions and each open question with a
recommendation. The person can object by sending a new instruction.
The report stays above the composer until replaced or cleared with
/autopilot off. The permission hook observes an ask. The checker asserts
shell permission for the exact command as the session agent. The plugin
never grants, denies, saves or replies to a permission.

## Limits worth knowing

* The owner must trust the checkout, checker and provider. A check runs as
  local code without shell interpolation. It can still execute code from
  the repository. A green exit certifies only what that check covers.
  The plugin cannot detect a weakened test suite or prove that independent
  work is exhausted. No check means no verified completion.
* Set positive integer `turns`, `seconds` and `tokens` in autopilot.json.
  Defaults are 20 model steps, 600 seconds and 100000 tokens. Usage includes
  cached and reasoning tokens. The text endpoint lacks usage, so its input
  and output lengths serve as an estimate. Usage is checked at boundaries
  and can overshoot by one call. Cancellation cannot retract completed work.
  Three identical failed diagnostics stop the run, even across incidental
  edits. A changed diagnostic resets the counter. Only the first 2000 and
  last 4000 characters of long outputs are used. Different noise can hide
  repetition. Control codes and common credential assignments are scrubbed,
  with no guarantee of full redaction.
* Detection and vetoes use English patterns. An implied reference, a
  paraphrase or an unrecognized quantity can be missed. A valid sentence
  number does not prove that the sentence grants authority. A mistaken
  judgment can lead to real actions before anyone reads the closing report.
  A quote in that report makes the decision auditable. It cannot undo it.
* The extra tool guard recognizes common sensitive names, shell commands
  and patch deletions. It allows a small set of matched git push, gh issue
  create and send forms within their quantities. It may block a valid
  request in another form. It cannot validate arbitrary scripts, tool
  aliases, actual issue identities, hidden side effects or what another
  agent already did. OpenCode permissions remain the enforcement boundary.
