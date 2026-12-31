# Follow the symptom

| Symptom | Next check |
| --- | --- |
| Cannot import `kinds` | With `from kinds import Bin`, run in the folder with `schema.toml`. For `from park.kinds import Bin`, run in its parent with paths starting at `park/`. Use the same directory for every command. |
| Build error | Check the schema, generated imports, id, settings names and compiler's suggested replacement. Rebuild matching modules and measurements together. |
| “must return check(…)”, “is no yes or no” or “would drop a comparison” | A limit in the signature is only compared inside the returned `check`, all limits in one call with commas. Remove the `if`, `and`, `Pass()` or `Measured` that the line names. |
| “say how it compares” | Add `round_to=` one step in the unit of the name, such as `mm(1)`, to round the reading as older rules did, or `exact=True`. |
| Example differs | Check expected key, pin and reading independently. A `look` can mean another limit still passes. Add the nearest failure. |
| Example says `everything passes` | A pass and a skip can both say this. The wrong expectation stops the rule. Follow the steps below. |
| No comparison | Check kind, job, rejected row, disabled exception and empty search. Copy the exact key including target and station. |
| Gap | Distinguish a missing value, link, target table or survey. Inspect `about`, `cause`, `missing` and alternatives. Never guess a value to clear it. |
| One missing partner erased others | Move uncertain reads inside that partner's emission callback. |
| Stops | Check an empty index, overflow, duplicate emission or fuel. Guard the empty case explicitly. Check for unbounded loops before raising budgets. |
| Wrong value | Check whether the limit uses the rounded or full reading. Check plan versus height, distance to an area versus its border and declared units. |
| Right reading, wrong result | Inspect the winning layer and `where`. Check the report's build and notes for changed source, settings or profiles. |

To distinguish a pass from a skip, work in a copy. First set aside
only the wrong expectation. Keep an example with a real finding.
Judge the same rows with `--record-passes` and keep the new run.
Explain the full key in that run. A pass appears in `passed` and
explains as `pass`. A `Skip` explains as `skip` with its
reason, an older rule without a reading as `no_comparison`. Judge with
`--record-skips` to list all reasons.

To check for a changed build, use the report you saved earlier
(`original.json` here). Keep it unchanged. Supply the original map and
settings. Explain runs the current rule and compares the two builds.
Read `warning` even on exit 0. Check the old verdict in the saved report.

```sh
lox explain 'bin.fill/F' . --map map.json --report original.json --json
```

To reproduce a fuzz failure, use the failing seed.

```sh
lox fuzz rules/bin_fill.py --seed 17 --json
```

Keep the seed and exact JSON. For a timeout save `last.map`
and `last.index`. Repeat with more seconds. Keep coverage for a window
and the selected id for a selection failure. A reduced example can lose
those details. Test renamed ties, missing fields and reversed rows.
A rule that pins the first `incoming` link can fail the reversed rows
check by design, so use `--skip rows` for that rule.
Compare `branches.missing` in try and fuzz. Several offsets on one
line can include checks added by the compiler. For an `ids` failure,
check tied searches and reverse links. A reverse property lists distinct
sources by ascending map ID bytes. `incoming` keeps repeats in concrete
kind number, live row and forward list order. Check the loader's row sequence. Compare recorded passing keys
after undoing the rename. Check a proposed answer before adopting it.
