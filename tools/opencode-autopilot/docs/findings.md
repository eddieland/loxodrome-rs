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

1. Look backward for an explicit request. Compare act, target, recipient,
   quantity and later holds. Quote the original sentence when matched. A
   recognized extra action or count gets its own deferred question. Reject
   changed targets and unapproved sensitive acts. Recognize numbered steps
   in an approved plan, keeping any new external act separate.
2. Apply protected categories and project phrases. The arrays match literal
   case-insensitive substrings. Person wins a conflict. Run the configured
   command for concrete questions about results. Delegate simple local
   choices. Save the agent's lines beginning with `Decision:` in the report.
3. Only an unknown reaches the second judge. The built-in classifier in
   `identity-g49ga6fk.js:83–141` lists decision models and calls
   `ctx.experimental.generate.decisions`. Autopilot restricts that search
   to the session's provider. With `"model": "session"` it prefers an
   enabled decision model there, then uses the session's chat model via
   `ctx.experimental.generate.text` if there is no compatible decision
   endpoint or model. An explicit model ID selects a model on that same
   provider. Both stateless endpoints use OpenCode's base configuration.
   A project-only provider may be unavailable. A configured provider might
   itself be a gateway.
4. The request contains the agent's proposal, the person's sentences and
   the reserved list. A predicate answer needs one probability at least 0.9
   and the other three at most 0.1. Text requires four booleans with exactly
   one true. If the model says "asked", the rules must already have found
   a candidate local instruction to quote. Failure, ambiguity or a 3.5 s
   timeout defers the question. A failed decision call never causes a retry
   with a different model. Set `"model": false` to skip inference.
5. The agent gets an opportunity to finish independent work. It can report
   BLOCKED if only deferred decisions remain. When quiet, verify again.
   The final report appears above the composer and stays until cleared with
   /autopilot off or replaced. The permission hook only observes an ask.
   The checker asserts the session agent's shell permission for the exact
   command. The plugin never grants, denies, saves or replies to a permission.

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
* This is English-language pattern matching. It misses implied conditions,
  references across sentences and complex partial requests. It can delegate
  a decision the person should get. In [row 87](blind.md#unseen-30), "in
  one pass" triggered the check rule and lost the question about eleven
  extra tenants. Only the configured check ran in the simulation. The
  second judge never saw it. Keep high-impact tasks behind permissions.
* The extra tool guard recognizes common sensitive names, shell commands
  and patch deletions. It allows a small set of matched git push, gh issue
  create and send forms within their quantities. It may block a valid
  request in another form. It cannot validate arbitrary scripts, tool
  aliases, actual issue identities, hidden side effects or what another
  agent already did. OpenCode permissions remain the enforcement boundary.
