# Compare the answers

## Prepare the map

Keep the old input and output before adapting units, ids or coordinates.
Write down the conversion. Keep zero. Omit unknown fields, including
any codes the owner confirms mean unmeasured. Keep explicit none where
allowed. Give `[]` for a known empty list or table. Preserve repeats.

For local offsets from a known landmark, use the experimental Python
helper `position` while preparing rows. It resets the current judgement.
Here the origin is 0° east, 0° north and the point is 3 m east, 4 m north.

`positions.py`

```python
import json

from loxodrome.rules import meters, position

print(json.dumps(position(0, 0, meters(3), meters(4))))
```

This gives longitude then latitude in integer nanodegrees for
`"crs":"OGC:CRS84"`. Use one origin and offsets within 20 km.
For projected coordinates transform from the survey's CRS first.
Check ties and search edges again on the map grid.

## Compare one map

Start in the folder with `schema.toml` and `rules/` for imports from
`kinds`. Substitute your file, kind, field, question and map throughout.

```sh
lox find . Bin.level
lox find . --words "too full"
```

After writing, check examples and save the active results. Keep the
same overrides for both systems. Exit 4 from judge means findings.
A stopped rule or refused input cannot establish agreement.

```sh
lox try rules/bin_fill.py --map map.json --json
lox said . bin.fill
lox judge . --map map.json --record-passes --keep port.lox --json > port.json
lox replay port.lox
lox explain 'bin.fill/A' port.lox --json
lox fuzz rules/bin_fill.py --seed 17
```

Read the engine version from replay on the build machine or the
`engine` field on the first JSON line of the kept run. The rule's own
version, package version and `words_of_core` are different facts.
Replay can reproduce a stopped run. Check the original report too.
Watch can include line information and give a different module digest.
Compare maps using the same judge build.
Protect the kept run like the original map. It contains every row.

For rounded limits, `passed` records keys. Keep the same rounding.
To check a passing reading use the explain command above on the kept
run. Check `status`, `readings` and pin for each entry in `occurrences`.
Here A passes at 800 mm. The short list in `try` (`map.nearly_fail`)
can show the reading before rounding and omits other passes.
For an expected skip, check the row and look for `skip` with its reason,
`off` or `no_comparison`. A missing row or rule needs investigation.
With `each`, a known empty list can schedule zero jobs. Explain on
the first id can say `not_judged`. Check the list and all link keys
before concluding there was nothing to compare.

Match the union of full keys, including both ends, targets and stations.
Keep repeated occurrences. For each, compare finding, pass, gap and
no comparison separately. Check readings in the same unit, bounds,
reasons and pins. Check trials, missing tables, rejected rows and stops.
If the old tool only lists faults, instrument it or obtain an independent
pass list. Mark coverage open until then. Silence proves nothing.

For example a bin at 800 mm passes an inclusive maximum. If the old
check flags it, list the key, both outcomes, readings and the two
inequalities. Ask which should stand. Keep a regression example and
the original difference even after fixing it. Reconcile every row
against recorded decisions. A zero net change in counts proves little.

## Check a compiled file

Judge takes the source folder. To check an exported Python rule against
the saved build, stay in that folder and name the module explicitly.
Read any `warning` even if the key gives the same verdict.

```sh
lox compile rules/bin_fill.py --out compiled/bin_fill.wasm
lox explain 'bin.fill/B' . --rule compiled/bin_fill.wasm --map map.json --report port.json --json
```

This checks one key. Replay the kept run to compare the whole report.

## Compare more maps

If a trusted adapter called old.py reads one map on standard input
and prints a JSON array of findings, run this too.

```sh
lox fuzz rules/bin_fill.py --against 'cmd:python old.py' --seed 17 --cases 12
```

For a script with fixed rows, put the adapter outside the rule. Feed
the supplied rows into the old calculation. Check it against the
frozen input first. Record any maps the old inputs cannot represent.
Keep these cases open. Never turn them into an empty list of faults.

Return `key`, `measured` and `unit` per finding. Write progress to stderr.
For slow startup use the `stream:` prefix instead. Read one request per
line with `id` and `map`. Echo that id with `findings` on one line and
flush. External comparisons check finding keys, repeats and readings
only. They cannot check passes or gaps. A reference module with the
same schema and rule id can compare those too.

An `ids` failure means a rename mattered. For a tied search, the
first id can now belong to another thing. Save both maps from the
JSON failure (`map`, `changed`) and the new-to-old names in `undo`.
Run both checkers on each. Compare full passing keys too. An empty
example expectation cannot verify the winner. Keep the failure open
for review even if both systems use the same tie rule.

The first failure stops that search. Keep the seed, reduced rows and
both answers. Check the proposed example by hand. After review only,
`--differences` accepts a JSON array of exact approved differences.
Retest for the next one. Never widen a tolerance to hide a verdict.
Exit 2 includes incomplete searches. Rerun with more time.

## Keep the rule through an engine change

Keep the source, helpers, schema, settings, profiles, examples, old
checker, fixed input, pass records and signed comparison. Protect the
kept run like the full map. Compiled modules are replaceable.

List operations in source and helpers. Check them against the project's
published promises. A successful build certifies no future stability.
If no list exists, ask the maintainer and mark that check open.
Prefer documented public rule helpers. Isolate any agreed experimental
operation in a small helper.

Rebuild the schema, generated kinds, measurements and rules together.
A format or core mismatch can require a fresh build. A changed word,
unit or schema can need a small source or settings edit. Check proposed
schema changes first. Repeat examples, comparison and fuzz. Review any
changed verdict before switching. Keep the old evidence even if the
new host cannot replay the old module.
