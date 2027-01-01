# Use lox at a terminal or in a tool

The wheel includes `lox init`, `lox help` and shell completion.
With `lox` installed, run the following in an empty folder. In a checkout
use `uv run --locked lox` and give `init` a new folder. Enter that folder
for the remaining commands. See `lox help COMMAND` for examples, exit codes
and what to do next. The original `--help` pages remain available.

```sh
lox
lox init
lox find . Bin.level
lox check .
lox judge . --map map.json --text
lox explain bin.fill/B --map map.json
```

The starter writes three files in an empty or new folder. Its Python rule
is a [plain check](plain-checks.md) with its limit in the signature. Use `lox said . bin.fill` to read them.
Shared rules can keep [settings in TOML](settings-decorator.md) instead.
B has 801 mm
of grain and a limit of 800 mm. Judge exits 4. F lacks a lid flag, so it has
no verdict. Try changing the expected 801 to 802 in the Over example and run
`lox check .` again. Restore the expectation before judging.

Only use trusted sources. Building can execute Python, generate kinds and
apply Ruff fixes. Run from the directory where the imports start. For the
starter, run `lox check .` beside `schema.toml` and choose a folder name
without hyphens. For `from example.playground.kinds import Swing`, run
`lox check example/playground` from the checkout root. Paths are relative
to the working directory. Commands never search parent folders for a project.

Bare `lox` welcomes a terminal user. With stdout redirected it retains the
0.1.0 usage error on stderr and exits 2. Use `lox help` for the welcome in
a pipe or `lox --help` for the command list and starting point. This bare
invocation stays a usage error even under a harness or with `LOX_OUTPUT`.

For [repeated questions](wiki/Profiling.md#repeated-across-judgements), run
`lox profile rules/bin_fill.py --map map.json --against clean --json`.
Read `again` within one judgement and `across` between judgements.
Check `repeats_lower_bound` and `repeat_sites_limited` for incomplete counts or locations.

Give `lox profile` a folder for [what its rules ask twice](wiki/Profiling.md#a-whole-folder).
That form is an experiment. It names your rules. `--share FILE` writes a new file without names for
somebody else and prints it. For JSON without names give `--json --anonymous`. If these fail, they
say only which step did. Run the same command without the option for the reason.

## Compare rule folders

Run [shadow](results.md#try-a-candidate-folder) on two trusted Python
projects. The first folder sets the exit code. Read both sides even on 0.
Each side is judged as `lox judge` would judge its folder in the same
environment, but a module under the package name of either side has to come from
the side's own folder.

```sh
lox shadow park candidate --map park.json --html comparison.html
lox shadow park candidate --map park.json --json
```

Shadow always returns the full comparison. Check `incomplete`
and inspect each report's gaps, missing tables, stops and trials.

## Completion for the current shell

Run just one line, in Bash, Zsh (after compinit), or Fish respectively.

```sh
source <(lox completion bash --text)
source <(lox completion zsh --text)
lox completion fish --text | source
```

The command prints a script and edits no files. It points to this installation's
Python and completion helper. Tab ignores PYTHONPATH, site startup hooks
and user packages. Source it again after moving or upgrading
the installation. To keep it, put the line in your own shell startup file.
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

## Automatic output

Explicit flags win. The last format flag wins if they conflict. Next,
`LOX_OUTPUT=text` or `LOX_OUTPUT=json` selects the enhanced format.
`LOX_OUTPUT=json` explicitly selects JSON even at a terminal.
Otherwise terminal output and ordinary pipes retain 0.1.0 behaviour.
Only the following non-terminal harness signals enable automatic JSON.
A generic AGENT flag, CI and TERM alone have no effect. Use `lox help` or
`lox help COMMAND` to read the current mode and reason. A child process
can inherit a signal. Use the explicit format in scripts that source code,
write generated types or save a report.

| Harness | Signal | Evidence checked |
| --- | --- | --- |
| OpenCode | `OPENCODE=1` | [v1.19.6 CLI startup](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/index.ts) sets it alongside the generic AGENT and OPENCODE_PID. |
| Claude Code | `CLAUDECODE=1` | [2.1.63 distribution](https://registry.npmjs.org/@anthropic-ai/claude-code/-/claude-code-2.1.63.tgz), package/cli.js shell child environment beside GIT_EDITOR. |
| Codex | nonempty `CODEX_THREAD_ID` | [Rust 0.180.0 shell environment](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/protocol/src/shell_environment.rs#L172-L175) injects the thread id when provided. No dependence on installer or sandbox flags. |
| Gemini CLI | `GEMINI_CLI=1` | [core 0.74.1](https://registry.npmjs.org/@google/gemini-cli-core/-/gemini-cli-core-0.74.1.tgz), package/dist/src/services/shellExecutionService.js sets GEMINI_CLI_IDENTIFICATION_ENV_VAR in baseEnv. |

A harness marker alone leaves these streams unchanged so redirects still work.
`types` writes TypeScript and `describe` writes Markdown. `layout`, `said`
and [`json-schema`](json-schema.md) write JSON.
`schema-change` writes its report, `upgrade` writes a patch and
`completion` writes shell code. `judge --record-passes` keeps its portable
report. Use `lox --json COMMAND` to request CLI metadata for any of them.

A harness receives up to ten entries per pageable collection. For a
complete response, put `--json` before the command. Selecting JSON with
`LOX_OUTPUT` also returns the entire result. A pseudo-terminal needs
an explicit override to enable JSON.

## Scripts

Always name the output format in a script that reads lox. An agent may start the
script, and child commands inherit its environment. Use `lox --text types .`
for source text, `lox --json check .` for CLI diagnostics and
`lox judge . --map map.json --json` for the portable report. Check the
exit status separately. `lox --json judge` returns 4 for findings. The old
`lox judge --json --make` invocation keeps exit 0 for a completed judgement
with findings.

## Explicit formats

Put `--json` **before the command** for a single result with CLI metadata.
Use `--text` for human output, including the first finding key and notice
of unmeasured rules on judge. With `--keep`, the suggested explanation
uses the saved inputs even if you later edit the map. These flags work with
help too.

```sh
lox --json check .
lox --json judge . --map map.json --limit 10
lox --json judge . --map map.json --limit 10 --offset 10
lox --json judge . --map map.json --full --record-passes > run.json
lox report . --map map.json --report run.json
```

**0.1.0 callers.** The old `lox judge . --map map.json --json` still writes
the portable report. The same local option on try, watch, explain, find,
profile, fuzz and schema-change keeps its original format and error streams.
A new paging option opts into the envelope. For commands without a previous
JSON mode, either position works. Ordinary said, layout and judge with
`--record-passes` keep their original JSON. The enhanced guide is
`lox help COMMAND`. `--help` also points to `lox init`.

Each JSON response is one object, one per line for watch. The results stay at
the root where existing clients read them. Added `cli` contains `command`,
package `version`, `exit`, `ok` (exit zero), `next`, and `problems` with
`message`, `action`, `file`, `line` and `rule` (null when unknown).
A rule's `version` and map `problems` keep their meanings. On exit 4, `cli.status` is `findings`.
A finding is a verdict, separate from CLI diagnostics. With the global
option even a usage error gives a JSON response. Logs and compiler
messages go to stderr. Use `--once` for a single watch result. Use `--text` for Markdown, TypeScript and completion scripts.

Use `--limit N` to bound each collection in check, try, judge, explain,
find, schema-change or fuzz. `cli.page.totals` gives counts before slicing,
including trials. Use `cli.page.more` in place of the current paging options for the next page.
The entire run determines status. Pages rerun the command, so keep inputs
fixed. For a folder try, `cli.page.failures` gives commands for the next
failures of each truncated rule. Paged find keeps `matches` and omits the
full inventory in `uses`. Use `--full` for that inventory and comparisons.
Judge validates the complete `--spill` report on disk before writing stdout.

`unmeasured` names rules that completed with no calls or only empty returns
and no emitted candidates. Inspect their scope, switches and data. A gap has
its own explanation. Neither a gap nor an empty return establishes a pass.
This field belongs to the command. Kept evidence and host comparisons omit it.

## Compiled modules

`judge`, `replay`, `explain` and `report` keep the native code of each module
in `~/.cache/loxodrome/modules` (macOS: `~/Library/Caches`), at most 64 MB.
Set `LOX_MODULE_CACHE=off` to do without it, or give the full path of another
folder. You can delete the folder at any time. Verdicts are never kept. See
[what is checked and what a bad entry could do](rust-command.md#the-cache-of-compiled-modules).

## Exit codes

| Exit | Meaning |
| --- | --- |
| 0 | Completed. Check gaps, missing tables, unmeasured rules and trial results. |
| 1 | Failed check, build, comparison, search or rule. Inspect stopped rules and examples. |
| 2 | Bad invocation, setup failure or incomplete fuzz search. |
| 3 | Refused map on judge, report, watch or explain, or the active side of shadow. |
| 4 | Active findings on judge, shadow or report, including warnings. |
| 5 | Report publication failed. The offline file remains. |
| 130 | Interrupted. |

For judge, setup precedes refusal, then stops, findings and success.
Trial results never set that status. Watch compares saves and try checks
examples, so a finding on the preview map alone does not fail either.
Replay compares answers. Explain diagnoses a key even when it failed a limit.

What happens with a file in `rules/` that a command cannot use follows from what
it answers:

- **For each rule by itself: it goes on and ends with 1.** `judge`, `report`, `check`,
  `compile` and `try` set a rule aside if nobody can read, build or load it or if
  another one has its id. But the wheel builds no Rust or TypeScript, so those four
  that build refuse the folder with 2. `check` takes only Python.
- **For the whole folder: it ends with 2.** With `find`, `schema-change` and `fuzz` the
  missing rule could be the one that counts. Only `find` goes on past a source that it
  can read and that has no rule settings, with a warning.
- **For one rule: it goes on with a warning**, and the exit code is that of the answer.
  `explain` ends with 2 only if two files have the id, unless `--rule` chooses one. If no
  rule is left it still ends with 0, so a script reads `status` and `left_out` in the JSON.
  `profile FOLDER` measures what builds, and ends with 2 if nothing does.

A module with the id of a source that was judged is an old one. Beside sources a
module counts only for the Rust or TypeScript rule of the same name.
`judge`, `report`, `explain` and `find` [name each file](explain.md#left-out) that
their answer says nothing about. If `rules/` itself cannot be read, all end with 2.

Rules are the files directly in `rules/` that end in `.py`, `.rs`, `.ts` or
`.wasm` in lower case. So `b.PY`, `rules/more/b.py` and a rule in
`rules/__init__.py` are not rules for any command, and none names them.

### Changed since 0.2.0

A script that compares exit codes can meet these. Each has its reason in the rule above.
`judge` 2 → 1 says that `lox judge` ended with 2 in 0.2.0 and ends with 1 now. Rust is the
same as TypeScript. `profile` is `lox profile FOLDER`, which is new.

[`python -m tests.exit_codes`](../tests/exit_codes.py) runs both versions on each of these
folders and prints the table. Do not edit it by hand.

| In `rules/` | Beside a good `z.py` | Beside a good `z.wasm` | Beside its own `b.wasm` | Alone |
| --- | --- | --- | --- | --- |
| a good rule with another id | `profile` 2 → 0 | `profile` 2 → 0 | `profile` 2 → 0 | `profile` 2 → 0 |
| a second rule with the id | `explain` 0 → 2 | `report` 1 → 0, `profile` 2 → 0 | `profile` 2 → 0, `schema-change` 0 → 2 | `profile` 2 → 0 |
| `.py`, a link to nothing<br>`.py`, a folder | `report` 0 → 1, `profile` 2 → 0, `fuzz` `find` `schema-change` 0 → 2 | `judge` `compile` `try` 2 → 1, `report` 0 → 1, `find` `schema-change` 0 → 2 | `judge` `compile` `try` 2 → 1, `report` 0 → 1, `find` `schema-change` 0 → 2 | `judge` `report` `compile` `try` 2 → 1, `find` `schema-change` 0 → 2, `explain` 2 → 0 |
| `.py` without the right to read it | `judge` `report` `check` `compile` `try` 2 → 1, `profile` `explain` 2 → 0 | `judge` `report` `check` `compile` `try` 2 → 1, `explain` 2 → 0 | `judge` `report` `check` `compile` `try` 2 → 1, `find` `schema-change` 0 → 2, `explain` 2 → 0 | `judge` `report` `check` `compile` `try` 2 → 1, `explain` 2 → 0 |
| `.py`, empty | `report` 2 → 1, `profile` `explain` 2 → 0, `schema-change` 0 → 2 | `report` 2 → 1, `schema-change` 0 → 2, `explain` 2 → 0 | `report` 2 → 1, `explain` 2 → 0 | `report` 2 → 1, `explain` 2 → 0 |
| `.py` with a syntax error | `profile` `explain` 2 → 0 | `explain` 2 → 0 | `explain` 2 → 0 | `explain` 2 → 0 |
| `.py` that the checks refuse<br>`.wasm` with another id | `profile` 2 → 0 |  |  |  |
| `.py` that does not load | `report` 2 → 1, `profile` `explain` 2 → 0 | `report` 2 → 1, `explain` 2 → 0 | `report` 2 → 1, `explain` 2 → 0 | `report` 2 → 1, `explain` 2 → 0 |
| `.ts`, not compiled | `schema-change` 0 → 2 | `schema-change` 0 → 2 |  | `explain` 2 → 0 |
| `.ts`, a link to nothing<br>`.ts`, a folder | `judge` `report` `compile` `try` `fuzz` `find` `schema-change` 0 → 2 | `report` `find` `schema-change` 0 → 2 | `find` `schema-change` 0 → 2 | `find` `schema-change` 0 → 2, `explain` 2 → 0 |
| `.ts` without the right to read it | `explain` 2 → 0 | `find` `schema-change` 0 → 2, `explain` 2 → 0 | `find` `schema-change` 0 → 2, `explain` 2 → 0 | `explain` 2 → 0 |
| `.wasm` with the id, as from before a new name | `report` 1 → 0, `profile` 2 → 0 | `explain` 0 → 2 |  |  |
| `.wasm`, empty or cut off | `profile` 2 → 0, `fuzz` 0 → 2 | `explain` 2 → 0 |  | `explain` 2 → 0 |
| `.wasm`, a link to nothing<br>`.wasm`, a folder | `report` 0 → 1, `profile` 2 → 0, `fuzz` `find` `schema-change` 0 → 2 | `report` 0 → 1, `find` `schema-change` 0 → 2, `explain` 2 → 0 |  | `report` 2 → 1, `find` `schema-change` 0 → 2, `explain` 2 → 0 |
| `.wasm` without the right to read it | `report` 2 → 1, `profile` `explain` 2 → 0 | `report` 2 → 1, `explain` 2 → 0 |  | `report` 2 → 1, `explain` 2 → 0 |
| nobody may read `rules/` | `check` `find` `schema-change` 0 → 2 | `check` `find` `schema-change` 0 → 2 | `check` `find` `schema-change` 0 → 2 | `check` `find` `schema-change` 0 → 2 |

Apart from files in `rules/`, `lox report --out` now ends with 2 if it would replace
`schema.toml` or another input. 0.2.0 wrote over it.

## Design references

We inspected `uv --help`, `ruff --help`, `gh --help` and `cargo --help`.
The short opening and one-line descriptions follow uv and Ruff, grouping
by task follows gh, and shared options and explicit next commands follow
Cargo. Like `gh completion`, printing a script leaves installation to its caller.
See [the first-use transcripts and comparison](cli-trials.md).
