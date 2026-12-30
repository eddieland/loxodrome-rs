# Use lox at a terminal or in a tool

In an empty folder with the development wheel, run the following. In a checkout use
`uv run --locked lox` and give `init` a new folder. Enter that folder for the remaining commands. See `lox help COMMAND` for examples, exit codes and what to do next. The original `--help` pages remain available.
The published 0.1.0 wheel predates this interface.

```sh
lox
lox init
lox find . Bin.level
lox check .
lox judge . --map map.json
lox explain bin.fill/B --map map.json
```

The starter writes three files in an empty or new folder. Its Python rule
puts settings directly on `@rule`. Use `lox said . bin.fill` to read them.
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
a pipe or `lox --help` for the command list and starting point.

For [repeated questions](wiki/Profiling.md#repeated-across-judgements), run
`lox profile rules/bin_fill.py --map map.json --against clean --json`.
Read `again` within one judgement and `across` between judgements.
Check `repeats_lower_bound` and `repeat_sites_limited` for incomplete counts or locations.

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

## Design references

We inspected `uv --help`, `ruff --help`, `gh --help` and `cargo --help`.
The short opening and one-line descriptions follow uv and Ruff, grouping
by task follows gh, and shared options and explicit next commands follow
Cargo. Like `gh completion`, printing a script leaves installation to its caller.
