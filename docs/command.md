# Use lox at a terminal or in a tool

In an empty folder with the development wheel, run the following. In a checkout use
`uv run --locked lox` and give `init` a new folder. Enter that folder for the remaining commands.
The published 0.1.0 wheel predates this interface.

```sh
lox
lox init
lox find . Bin.level
lox check .
lox judge . --map map.json
lox explain bin.fill/B --map map.json
```

The starter writes four files only in an empty or new folder. B has 801 mm
of grain and a limit of 800 mm. Judge exits 4. F lacks a lid flag, so it has
no verdict. Try changing the expected 801 to 802 in the Over example and run
`lox check .` again. Restore the expectation before judging.

Only use trusted sources. Building can execute Python, generate kinds and
apply Ruff fixes. From inside `rules/`, try `lox check ..` and
`lox try bin_fill.py --map ../map.json`. Explicit output paths are relative
to the caller. The nearest enclosing schema sets the project root.
For unusual imports, start where Python imports start and give explicit paths.

## Completion for the current shell

Run just one line, in Bash, Zsh (after compinit), or Fish respectively.

```sh
source <(lox completion bash --text)
source <(lox completion zsh --text)
lox completion fish --text | source
```

The command prints a script and edits no files. It points to this installation's
Python and completion helper. Tab ignores PYTHONPATH, site startup hooks
and user packages. Source it again after moving or upgrading the installation. To keep it, put the line in your own shell startup file.
Try Tab after `lox check . bin`, `lox find . Bin.`, or `lox judge . --profile `.
For finding keys, put the evidence first, e.g. `lox explain --report run.lox `
or `lox explain --report run.json `. With no explicit file it looks for
`*.lox`, `run.json` and `report.json` here. It reads the saved findings,
including trials, without invoking a judge. Profiles are TOML file suggestions
from the project, profiles and data folders. The shell handles ordinary paths.

Tab reads literal declarations near the start of source files (first 64 KiB).
Computed names can be missing and commented or invalid declarations can appear.
It reads up to 16 MiB per report, including preceding expanded slots of a kept
run. It does no source imports, type checking, compiling or cache writes.

## Output and cost

`--text` and `--json` work before or after the command. The last one wins.
Otherwise `LOX_OUTPUT=text` or `LOX_OUTPUT=json` wins. Next a terminal gets text.
For non-terminal stdout only, the signals below select JSON. A pipe, CI,
`TERM` or a generic agent flag alone leaves text in force. Check the first
line of help to see the decision. Subprocesses can inherit these signals.
Pin the format in scripts, especially when sourcing shell code or redirecting
generated types. A harness using a pseudo-terminal needs an explicit override.

| Harness | Signal | Evidence checked |
| --- | --- | --- |
| OpenCode | `OPENCODE=1` | [v1.19.6 CLI startup](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/index.ts) sets it alongside the generic AGENT and OPENCODE_PID. |
| Claude Code | `CLAUDECODE=1` | [2.1.63 distribution](https://registry.npmjs.org/@anthropic-ai/claude-code/-/claude-code-2.1.63.tgz), package/cli.js shell child environment beside GIT_EDITOR. |
| Codex | nonempty `CODEX_THREAD_ID` | [Rust 0.180.0 shell environment](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/protocol/src/shell_environment.rs#L172-L175) injects the thread id when provided. No dependence on installer or sandbox flags. |
| Gemini CLI | `GEMINI_CLI=1` | [core 0.74.1](https://registry.npmjs.org/@google/gemini-cli-core/-/gemini-cli-core-0.74.1.tgz), package/dist/src/services/shellExecutionService.js sets GEMINI_CLI_IDENTIFICATION_ENV_VAR in baseEnv. |

Each JSON response is one object, one per save for watch. The results stay at
the root where existing clients read them. Added `cli` contains `command`,
package `version`, `exit`, `ok` (exit zero), `next`, and `problems` with
`message`, `action`, `file`, `line` and `rule` (null when unknown).
A rule's `version` and map `problems` keep their meanings. On exit 4, `cli.status` is `findings`.
A finding is a verdict, separate from CLI diagnostics. Even a usage error gives a JSON
response. Logs and compiler messages go to stderr. Use `--once` for a single
watch result. Use `--text` for Markdown, TypeScript and completion scripts.
For compatibility, unflagged said, layout and judge with --record-passes
produce their original bare JSON in a plain pipeline. A refused map also
retains its original portable JSON on an ordinary pipeline. With `--text`
or at a terminal, judge explains the refusal on stderr.

In automatic harness mode check, try, judge, explain, find, schema-change
and fuzz start with up to ten entries per pageable collection. The entire
run determines the status. `cli.page.totals` gives counts before slicing,
including trials. Append `cli.page.more` to repeat for the next page.
Pages rerun the command, so keep inputs fixed. For a folder try,
page through the rules and use `lox try RULE --map FILE` to page through
failures within one rule. Nested records such as fuzz counterexamples
and find evidence can still be large. Ask explicitly for JSON to keep
the full report. Disk batches with --spill always need full JSON.

```sh
lox judge . --map map.json --json --limit 10
lox judge . --map map.json --json --limit 10 --offset 10
lox judge . --map map.json --json --full --record-passes > run.json
lox report . --map map.json --report run.json
```

## Exit codes

| Exit | Meaning |
| --- | --- |
| 0 | Completed. Check gaps, missing tables, unmeasured rules and trial results. |
| 1 | Failed check, build, comparison, search or rule. Inspect stopped rules and examples. |
| 2 | Bad invocation, setup failure or incomplete fuzz search. |
| 3 | Refused map on judge, report, watch or explain. |
| 4 | Active findings on judge or report, including warnings. |
| 5 | Report publication failed. The offline file remains. |
| 130 | Interrupted. |

For judge, setup precedes refusal, then stops, findings and success.
Trial results never set that status. Watch compares saves and try checks
examples, so a finding on the preview map alone does not fail either.
Replay compares answers. Explain diagnoses a key even when it failed a limit.

`unmeasured` names rules that completed with no calls or only empty returns
and no emitted candidates. Inspect their scope, switches and data. A gap has
its own explanation. Neither a gap nor an empty return establishes a pass.
This field belongs to the command. Kept evidence and host comparisons omit it.

## Design references

We inspected `uv --help`, `ruff --help`, `gh --help` and `cargo --help`.
The short opening and one-line descriptions follow uv and Ruff, grouping
by task follows gh, and shared options and explicit next commands follow
Cargo. Like `gh completion`, printing a script leaves installation to its caller.
See the [trial transcripts](cli-trials.md).
