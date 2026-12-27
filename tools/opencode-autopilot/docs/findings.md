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
