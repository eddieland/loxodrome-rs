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
file, line and column. Fix the expression there and check again.

Select Python rules by id or by path from the current directory. Absolute
paths work too. Results follow the selectors in order, including repeats.
With selectors, a duplicate id anywhere in the folder makes the request
ambiguous and exits 2. Without selectors the affected rules fail and the
rest still run. Only selected rules go to Ruff. If it edits a file, mypy
checks the batch again before compilation.

For each file stem, `check` looks at the same source as `judge`, in order of
preference Python, Rust, TypeScript. A translation with the same stem is
one rule. Two stems claiming the same id conflict even across languages.
`check` reads literal ids in Rust's `Rule::new` and TypeScript's exported
`rule` without building or running those sources. If it cannot read the id
it exits 2. Use `make judge` in a checkout to run a mixed folder.

Only a run on the intended map with its profile can reveal missing tables,
data-dependent gaps, overrides, stops or exhausted budgets on those rows.
Use `judge --record-passes` and look up the comparison key to prove a pass.
An example with no findings can also mean the rule skipped a comparison.

## What changed

One process loads a folder. It checks types and formats up to 320 files at a time.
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

With 300 rules, raising the batch size from 64 to 320 cut the median cold
check from 9.09 s to 7.45 s and the median unchanged check from 5.15 s to
4.25 s. Cold peak memory of the largest process rose from 96 to 103 MiB.
The two sizes alternated twice on the same code, each time with one cold
check and three unchanged checks on Linux x86-64 with four CPUs and Python
3.12.14.

At this size the larger batch starts the tools once instead of five times.
One bad file can make up to 319 neighbours repeat validation. Python imports
and examples can read inputs outside the compiler's source list, so a module
cache hit cannot prove a verdict.

The original comparison of Python alone (`41f0c76`) and the first compiled
check (`0ebb65d`, 64 files per batch) used the same script and interpreter
for both versions. Each pair gives median **cold / unchanged** wall seconds
over three runs on Linux x86-64 with four CPUs and Python 3.12.14.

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

## Rules

Before writing a set of rules, see [what stays stable](rule-stability.md)
and [how older sources fared](rule-history.md).
For an old rule, [review the changes](rule-changes.md).
Run `lox upgrade FOLDER` for a diff. Add `--write` to apply it.

**To write or review a rule**, [choose a guide](../AGENTS.md)
or [install the skills in your project](skills.md).

[Find rules by what they use or ask](find.md) with `lox find FOLDER Swing.seats`. Compare a draft with `lox find --like rules/name.py`.

[Choose the command](#which-command-proves-a-rule-runs) for the evidence you need.
`lox check FOLDER` runs the examples in Python and in the compiled rule.
`lox judge FOLDER --map FILE --json` runs the map. Read `stopped` and
`tried.stopped` before using a partial result.

A rule can measure once, [once for each neighbour](../tests/park/rules/post_room.py), or give [a reason for no verdict](../tests/park/rules/chute_grade.py). The engine compares each value against the applicable limits. [Below and Above](numbers.md#when-equality-fails) fail at equality. A [band](numbers.md#fail-between-two-values) checks one value against two ends together. An empty return with no measurements gives no comparison key.

By default a quantity rounds to the unit in its limit name. Use `AtMost("max_gap_mm", Length, exact=True)` to flag 1500.3 mm against 1500 mm. See [full readings and the map grid](numbers.md#full-readings).

The [park rules](results.md) show how to keep a missing height local to one crossing, give two faults on one pair different keys, compare a bound, count the entries in a list and report a symmetric pair just once. Each example has Python, TypeScript and Rust sources in [tests/park/rules](../tests/park/rules). A finding with `bound` gives a lower or upper bound on the reported value.

Look up the version and digests by rule id in `builds`. Both `findings` and `gaps` have a `key` and an ordered list of `subjects`. A gap on a link names both ends when known. A finding names the limit and lists [other possible breaches](numbers.md#when-the-flag-is-missing). Use `--record-passes` to keep each passing key in `passed`, including under `tried`. Read [the report guide](results.md) and [how to write the rule](../RULES.md#more-than-one-answer).

The native host limits steps, memory and time. If a rule needs more, give
the multiplier and a reason in [`budgets.toml`](../tests/park/budgets.toml)
beside the schema.

### One measurement in three languages

The engine chooses the subjects, checks examples, applies the limits and
reports the result. The rule supplies the measurement. Here it divides
the length of the beam by the number of seats.

A rule is one file, in Python ([`swing_room.py`](../example/playground/rules/swing_room.py)), in Rust ([`swing_room.rs`](../example/playground/rules/swing_room.rs)) or in TypeScript ([`swing_room.ts`](../example/playground/rules/swing_room.ts)). Choose one language. The Rust and TypeScript builds below need a checkout.

In Python the type of the parameter says what to judge. The function calls [`room`](../example/playground/words.py) to do the division.

```python
@rule(
    "swing.room",
    version=1,
    limit=AtLeast("min_room_mm", Length),
)
def swing_room(swing: Swing) -> Measured:
    """Seats of a swing hang far enough apart."""
    if swing.seats == 0:
        return Measured.nothing()
    return Measured(room(swing))
```

All three versions share the limits and severity in [`swing_room.toml`](../example/playground/rules/swing_room.toml).

```toml
severity = "error"
min_room_mm = 1200
range = [500, 3000]
why = "Two children who swing side by side do not touch"
except = [
  { where = { age_group = "toddlers" }, min_room_mm = 900 },
]
```

A rule on a link takes both ends, and `each=Slide.ladders` says which link. `EXAMPLES` below it is a list of small maps and what the rule says about them. A file has one rule. See [the park settings and profiles](limits.md) for limits and exceptions.

A rule in Rust belongs to a crate like [`example/playground`](../example/playground/Cargo.toml): `build.rs` prints the kinds of the schema, and `lib.rs` lists the rules. The crate is built twice, as a program that says what a rule is, and as its module. `rust` in the [`Makefile`](../Makefile) has the three commands. A workspace of your own needs the profile `rule` of [`Cargo.toml`](../Cargo.toml), or a whole number that no longer fits is a wrong verdict. Neither they nor what judges with the module need Python.

A rule in TypeScript is compiled as one in Python is, by the same compiler, for the part of the language that rules need: [`RULES.md`](../RULES.md#where-the-languages-differ) has it. `make types` prints `kinds.ts` and checks the types; it also refuses `===` between two lengths, which is never true: write `a.equals(b)`. Building a module needs Node 22.15 or later, and nothing of Python. `script` in the [`Makefile`](../Makefile) has the steps.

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
- `uv run lox check .` checks types, compiles and tests examples in Python and WebAssembly.
  The compiler accepts a subset of Python. Keep the measuring function simple,
  without dictionaries, and put test data in `EXAMPLES`.
  For a subfolder `yard` run `lox judge yard` from its parent and write `from yard.kinds import Tree`.
- Building Rust and TypeScript sources, custom Rust measurements and the map viewer needs
  [the checkout](../CONTRIBUTING.md). A compiled measurement goes in `measures/`.
