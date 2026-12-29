# One folder of 256 rules

From the directory where imports start, run these commands on trusted Python
sources. As with a single file, Ruff can change them.

```sh
lox check nursery
lox compile nursery --out built
lox try nursery --json
lox judge nursery --map nursery/data/trays.json --json
```

`compile` prints the paths it built or reused. Use that list. An output
directory can also hold files from a previous build. `try` gives a report
per rule in `rules`. Both `try` and `judge` list build failures in
`stopped`, with `file`, `why` and the rule id if known. They still run the
good rules. A duplicate id sets aside every file with that id. Use a
literal id in `@rule` so the builder can still see it after a type error.
If the file cannot be parsed or the id needs evaluation, the builder may
have no id to compare. Read stderr for compiler diagnostics.

In `judge`, a failed build counts as an active stop even if the settings
request a trial. Only a loaded trial reports under `tried`. An incomplete
build returns 1 with or without `--spill`. A refused map takes precedence
and returns 3. A blocked cache path, a missing checker or invalid Ruff
settings return 2. Read the setup error on stderr. There is no report.
Fix the build before using `--keep`.

## Which command proves a rule runs?

| Command | What it checks for Python |
| --- | --- |
| `check FOLDER [ID or PATH …]` | Strict types, Ruff, settings, compilation and examples in Python and in the ordinary module. Never opens a project map. |
| `try FILE or FOLDER` | Builds with line information, runs compiled examples, probes limits and reports branch coverage. Tries the supplied or discovered map if available. |
| `compile FILE or FOLDER` | Checks types and builds modules with settings and examples. Does not run the examples. |
| `judge FOLDER` | Checks compiled examples, then runs admitted rules on the map with any profile. Inspect `stopped` and `tried.stopped`. |
| `watch FILE` | Rechecks one rule's compiled examples and compares map results on saves. |

An `ok` from `check` means the Python source passed both sets of examples
with the current measurements, settings and budgets. It includes trial rules.
A rule failure exits 1, a setup error 2. Read stderr for the compiler's
file, line and column. Fix the expression there and check again. Even a
filtered check validates the folder for duplicate ids. Ruff may edit sources.

Only a run on the intended map with its profile can reveal missing tables,
data-dependent gaps, overrides, stops or exhausted budgets on those rows.
Use `judge --record-passes` and look up the comparison key to prove a pass.
An example with no findings can also mean the rule skipped a comparison.

## What changed

One process loads a folder. It checks types and formats up to 64 files at a time.
If one fails it checks the survivors again. It remembers successful compiles
under `target/try`. It checks the compiler, sources including helpers and
generated kinds, settings, schema, examples, budget, build mode and output
bytes. It always runs the examples and map again when asked. The cache is
local to a trusted checkout. Use a separate checkout for concurrent builds.

`try` closes the map after each rule. It also finishes that rule's thread
to free the slots kept for earlier drawings. It prints one result at a time,
in file order. On a first run in one shared session the process grew from
34 to 74 MiB. Smaller type checks alone made no difference to that growth.

## Time to check

Run `uv run --locked python bench/many.py --check` on Linux. Each size
starts in a fresh directory without generated kinds, tool caches or modules.
The second process checks the same files unchanged. Both runs include CLI
startup and use three examples per rule. Neither includes installation.

Median wall seconds over three runs per version on Linux x86-64, four CPUs,
Python 3.12.14. Each pair gives **cold / unchanged**. Using the same script
and interpreter, alternate the installed code from `41f0c76` and this build.

- 1 rule went from 0.203 / 0.183 to 2.830 / 0.564.
- 30 rules went from 0.255 / 0.302 to 2.788 / 1.226.
- 300 rules went from 1.489 / 1.316 to 10.418 / 6.689.

The old command ran Python alone. The new one shares ordinary modules with
`judge` and the default folder `compile`. Even a warm check runs strict
validation, opens the modules and runs both sets of examples. To focus on
one rule, give its id or path after the folder.

## Earlier measurements of the folder commands

These figures predate compiled checks in `lox check`.

Generate a new folder with `uv run python bench/many.py nursery --time`
on Linux. There are eight crops, four comparisons, four calculations and
two sets of limits. Each rule has three examples. The map has 17 planting
trays, one with unknown counts.

One run on Linux x86-64, four CPUs, Python 3.12.14. Each cell gives wall
seconds and peak MiB. Linux `wait4` gives the largest process including
child tools. It does not sum concurrent processes.

| Task | `f84c645` seconds / MiB | Folder seconds / MiB |
| --- | ---: | ---: |
| Check | 0.59 / 26.6 | 0.81 / 27.5 |
| Compile | 65.49 / 95.3 | 3.12 / 96.2 |
| Try | 64.42 / 43.2 | 6.72 / 42.1 |
| Judge | 42.89 / 58.4 | 2.22 / 58.9 |
| Compile after one edit | 59.29 / 53.8 | 1.31 / 53.6 |
| Judge again | 42.02 / 58.4 | 2.17 / 59.2 |
| Judge with a syntax error | 19.64 / 44.4 | 2.33 / 61.9 |
| Judge with a duplicate id | 41.53 / 58.4 | 2.22 / 61.6 |

Run in table order with a fresh directory for each checkout. For the old
checkout use this same script with `--old` and its installed Python. It
calls `compile` and `try` once per file. The folder judge can reuse the compile step.
The edit changed one rule's text. One module rebuilt and 255 were reused.
Check took a little longer. Peak memory for a clean run hardly changed.

In a separate run with `--record-passes`, both checkouts gave identical
JSON, including 2,048 findings, 2,048 passes, 256 gaps and all 256 builds.

The old command stopped at the syntax error with exit 2. Now the other 255
run and keep their findings and gaps. With a duplicate the old judge ran
one of the two and stopped the other. Now both paths are named and the
other 254 run. Both incomplete runs exit 1. The script checks these counts
and restores the edited source.

This measures many Python rules on a small map. Rust and TypeScript still
need checkout tools. Rust builds a crate as a unit. These figures do not
predict the memory for a large map.
