# One folder of 256 rules

For a single rule see [how it works](#rules), [commands for the park](#work-on-one-rule) and [changes to try](#change-the-example).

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
settings return 2. Read stderr or `cli.problems` with `lox --json judge`. There are no verdicts.
Fix the build before using `--keep`.

Use [JSON pages](command.md) for a first look. Try `lox judge nursery --map nursery/data/trays.json --json --limit 10`. Read `cli.page.totals` before counting results. Keep the full output for comparison.

## What changed

`lox check` builds Python rules with the loader, type checker and compiler of
`judge`, in the same place, so `judge` can reuse the modules. With ids or paths
it checks only those files. It never changes a rule file. If Ruff would, `check`
tests the text that `judge` will get and names the file, still with exit 0.
The compiler's lines on stderr then count from that text. The rule then runs in a
copy of the folder tree that links to the other files, so a recursive search from the project
root that does not enter linked folders can find less than in `judge`.
On a read-only checkout with an up-to-date `kinds.py` it builds in a temporary directory.

mypy takes a source of the same size and the same whole second for unchanged.
If you saved a source in the current second, `check` first waits for it to end,
at most one second.

`check` does not run the built modules. Those examples run in `try` and `judge`.
A local `math.py` that hides Python's own can differ only there, so use `lox try`.

One process loads a folder. It checks types and formats up to 64 files at a time.
If one fails it checks the survivors again. A single file and a folder share
successful compiles of Python rules under `target/try`. The key covers the compiler, Python,
mypy and Ruff versions, sources including helpers and
generated kinds, settings, schema, examples, budget, build mode and output
bytes. It always runs the examples and map again when asked. The cache is
local to a trusted checkout. If a source changes during its build, `lox` keeps
no module and asks you to try again.

In a checkout, `make modules use=example/playground` and `make judge use=example/playground`
share those builds. They choose Python, Rust, then TypeScript for matching names.
Use `make module rule=example/playground/rules/swing_room.rs` for one implementation.
Changing languages or requesting branch coverage needs a matching module.
Changing only a map or a run profile reuses the build. The host still judges the new inputs.

The [build tests](../tests/test_build_cache.py) change one input at a time.
For Python they count calls even when the compiler would produce identical bytes.

| Edit in the playground | What needs a build |
| --- | --- |
| Save a rule or its settings, even with the old length and timestamp | That rule and any rules importing the changed source |
| Change a helper, including one used for examples | Rules using that helper |
| Edit the schema or install a new measurement edition | Rules in that folder |
| Replace the compiler or change a tool version | Rules using that toolchain |
| Damage a module or its stamp | That module |
| Move a swing on the map or change a limit in the run profile | None |

For Rust and TypeScript, use the checkout’s `module`, `modules`, `try` and
`judge` targets. They have no key. [Cargo and Node run each time](wiki/Rust-and-TypeScript.md#rebuilding-a-folder)
and know what changed. A module counts as reused if it came out the same.
The [language benchmark](../bench/languages.py) checks that one edit to an
independent rule in a hundred leaves 99 modules untouched. An edit that brings
new library code into a Rust rule can change the bytes of the others, not their answers.

| `lox compile --make` of 100 rules, in seconds | Python | Rust | TypeScript |
| --- | ---: | ---: | ---: |
| Unchanged, `fab58a8` | 1.01 | 122 | 66 |
| Unchanged, now | 1.01 | 1.04 | 2.45 |
| One edit, `fab58a8` | 1.00 | 121 | 65 |
| One edit, now | 0.97 | 2.21 | 2.24 |

These are medians on four CPUs, with both versions in turns. Python has five runs
of each. Rust and TypeScript have two of the old version and six of the new.
A single unchanged rule takes 0.5 s in Rust, as before, since Cargo and its lints
start each time. In TypeScript it takes 0.4 s instead of 0.8.

`try` closes the map after each rule. It also finishes that rule's thread
to free the slots kept for earlier drawings. Text and the original local
`--json` stream one result at a time. The new envelope collects the reports
in file order before paging them. On a first run in one shared session the process grew from
34 to 74 MiB. Smaller type checks alone made no difference to that growth.

## Measurements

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

## Rules

Before writing a set of rules, see [what stays stable](rule-stability.md)
and [how older sources fared](rule-history.md).
For an old rule, [review the changes](rule-changes.md).
Run `lox upgrade FOLDER` for a diff. Add `--write` to apply it.

**To write or review a rule**, [choose a guide](../AGENTS.md)
or [install the skills in your project](skills.md).

[Find rules by what they use or ask](find.md) with `lox find FOLDER Swing.seats`. [Find a measurement](find.md#find-a-measurement) with `lox find FOLDER --words crosses itself`, even before the first rule. Compare a draft with `lox find --like rules/name.py`.

A rule can measure once, [once for each neighbour](../tests/park/rules/post_room.py), or give [a reason for no verdict](../tests/park/rules/chute_grade.py). The engine compares each value against the applicable limits. [Below and Above](numbers.md#when-equality-fails) fail at equality. A [band](numbers.md#fail-between-two-values) checks one value against two ends together. An empty return with no measurements gives no comparison key.

By default a quantity rounds to the unit in its limit name. Use `AtMost("max_gap_mm", Length, exact=True)` to flag 1500.3 mm against 1500 mm. See [full readings and the map grid](numbers.md#full-readings).

The [park rules](results.md) show how to keep a missing height local to one crossing, give two faults on one pair different keys, compare a bound, count the entries in a list and report a symmetric pair just once. Each example has Python, TypeScript and Rust sources in [tests/park/rules](../tests/park/rules). A finding with `bound` gives a lower or upper bound on the reported value.

Look up the version and digests by rule id in `builds`. Both `findings` and `gaps` have a `key` and an ordered list of `subjects`. A gap on a link names both ends when known. A finding names the limit and lists [other possible breaches](numbers.md#when-the-flag-is-missing). Use `--record-passes` to keep each passing key in `passed`, including under `tried`. Read [the report guide](results.md) and [how to write the rule](../RULES.md#more-than-one-answer).

The native host limits steps, memory and time. If a rule needs more, give
the multiplier and a reason in [`budgets.toml`](../tests/park/budgets.toml)
beside the schema.

[Choose a language and see the same swing measurement in all three](languages.md).
Put one rule in each file with its [settings](../example/playground/rules/swing_room.toml) beside it.
A rule on a link takes both ends, and `each=Slide.ladders` says which link.
Python's `EXAMPLES` lists small maps and the answers you expect.
See [park settings and profiles](limits.md) for limits and exceptions.

## Work on one rule

Start with the [four park files](../loxodrome/README.md#rules-on-a-map-of-your-own).
Run these commands beside `schema.toml`. Only use trusted code. Python imports your
rules and Ruff can change them.

```bash
uv run lox try rules/tree_load.py
uv run lox fuzz rules/tree_load.py
uv run lox judge . --map data/rows.json --json
uv run lox explain tree.load/B --map data/rows.json
uv run lox compile rules/tree_load.py
uv run lox profile rules/tree_load.py --map data/rows.json
```

- `try` checks the types, formats and lints the source, compiles it, tests the examples and tries the map. Fix
  `wrong` and consider `look`. Write examples by hand first. A finding needs `fails`, a pass needs no third argument.
- [`fuzz`](fuzz.md) draws small maps from your schema and prints a reduced example when a check fails. Both `try` and `fuzz` report which branch sides they reach. The search clock starts after the build. [Keep a slow comparison program running](fuzz.md#compare-with-a-command) across maps.
- [`lox watch RULE`](watch.md) shows changes to examples, findings and gaps on save.
- [`lox explain KEY`](explain.md) checks one key again in a temporary directory, leaving the source tree unchanged. Use `--html FILE` for an offline drawing with measurements, limits and source lines.
- [`lox report --map FILE`](report-file.md) writes a single offline HTML file. Open it to filter findings, switch to a map or print an inspection sheet.
- [`lox report --to louvre`](louvre.md) also publishes a copy for comments. Install `loxodrome[louvre]` and try `--dry-run` first.
- [`lox replay run.lox`](keep.md) repeats a judgement saved with `lox judge --map FILE --keep run.lox` or `on.keep("run.lox", judges)`. The file includes the whole map and compiled rules.
- `judge` runs every rule. A passes, B has 4 apples and C has no verdict (`missing_value`). See `tried.findings`
  and `tried.gaps` while `trial = true`. Remove that line when ready to count the findings.
  A finding is a result. A stopped rule appears under `stopped` and makes the command fail unless on trial.
- `compile` writes `target/try/tree_load.wasm` and `target/try/schema.json`. Give both to the
  [JavaScript package](../page/README.md) together with the map. Rebuild with matching packages
  if a host refuses the rule's format, engine words or schema.
- `profile` saves timings under `target/profile` and compares with the last run. Use a larger map to draw conclusions.
  Pass `--against clean` to start afresh. `try`, `judge`, `explain` and `profile` take `--map FILE` and `--json`.
  The default map is the first JSON file by name in `data/`. `judge --profile FILE` applies TOML overrides.
- [Check a proposed schema with `lox schema-change OLD NEW`](schema-change.md) to see which rules and loaders need work before merging.

### Change the example

- For a [survey window](coverage.md), give a `covers` header with a shell in longitude and latitude nanodegrees. See `loxodrome.rules.run.Covers` for table overrides and incoming link bounds. A search or reverse read beyond that extent gives `outside_coverage`.
- Use the kind's snake_case name as the map key. For `AppleTree` use `apple_tree`. Each id is unique. Give `geometry` a position in
  **longitude, latitude**, in units of 10⁻⁹ degrees. In `draw`, use **east, north** in meters.
  Leave out a property whose value you do not know. An undeclared name rejects its row. `null` means a known absence for properties with `may_be_none = true`.
- Use `holds = "line"` on a geometry property for a path with two or more positions. To test its length, import `Length` and `mm`
  from `loxodrome.rules`, use `AtMost("max_length_mm", Length)`, `return Measured(path.geometry.length())` and
  `fails("B", mm(1001), at=(0, 0))` for a 1.001 m example. In TOML write `max_length_mm = 1000`, a whole
  number in the unit named by the limit. A finding points at the first vertex unless you set another place
  with `.at(...)` on the measurement. Include a failing example one unit beyond the limit. A larger violation
  alone could still fail if someone changed the limit by one.
- Use `AtLeast` for a minimum. Give every rule a distinct id and a Python docstring. Each file defines one
  rule and has a TOML file with the same stem. Keep a rule's version separate from the schema version.
- `uv run lox check .` runs the examples as Python and compiles each rule. The compiler accepts [part of Python](python/subset.md). Keep the measuring
  function simple, without dictionaries, and put test data in `EXAMPLES`.
  For a subfolder `yard` run `lox judge yard` from its parent and write `from yard.kinds import Tree`.
- Building Rust and TypeScript sources, custom Rust measurements and the map viewer needs
  [the checkout](../CONTRIBUTING.md). A compiled measurement goes in `measures/`.
