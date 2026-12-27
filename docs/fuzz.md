# Renaming two frames shortened a rope by a metre

One post carried a net and a slide. Both had an end equally close to it. `post.rope` followed the first one in ID order.
The same drawing needed **19 m** under one set of names and **18 m** under another. Try the reduced case yourself.

```bash
uv run lox fuzz tests/park/rules/post_rope.py --seed 1
```

On a fresh checkout, add `--seconds 120` so the park's custom measurements have time to build.
Case 3 prints both answers and an `Example` expecting the original answer under the new names. Decide how to resolve
the tie. Add any printed imports, paste the example beside yours and run `lox try`. Review proposed gap reasons.
For a stop, the example tentatively expects a pass. Keep the exact rows with `--json` too. Drawings in metres
cannot always reproduce grid rounding, a bad row or an absent column.

## Try your own rule

```bash
lox fuzz rules/tree_load.py
lox fuzz . --seed 42 --cases 200 --seconds 60
lox fuzz rules/tree_load.py --against earlier.wasm
lox fuzz rules/tree_load.py --against 'cmd:python old.py' --tolerance-mm 2
```

Run from the folder where imports begin. Give a rule in `rules/`, its folder, the folder with `schema.toml` or the schema itself.
A folder takes one file per stem, preferring Python, then Rust, then TypeScript. The wheel builds Python. Use a checkout
for Rust, TypeScript and building custom measurements. A compiled rule elsewhere takes `--schema path/to/schema.toml`.
Only run trusted sources and commands. Fuzzing can run even when an example fails.

The default is **64 maps per rule, seed 1, 19 seconds for the whole command** including builds. Allow more for cold builds.
Exit 0 means the requested run finished without a witness, 1 means a witness, 2 means setup failed or the run was incomplete.
Keep the same schema, modules, settings, options and seed to replay the stream. Case numbers start at zero.
Reduction tries deleting rows and their links, fields, list entries and vertices, then simplifying values. It repeats until
no such step keeps the failure or time runs out. Repeated links can share one target after reduction.
This is a local minimum.

A small generator in the shared engine uses the compiler's reads, the checked piece plan's dependencies and both versions'
settings. One fixed-width random stream per case works for all three languages without installing Hypothesis or fast-check.
It tries both sides of the reach and limits, equality, exception selectors, choices, explicit none, omitted values,
unknown heights, repeated and empty links, touching and crossing shapes, endpoints, coincidences and the date line.
For a band it tries equality and both neighbours of **each** end, including shared values and local exceptions.
A selector written as `false` on an optional link or choice gets an explicit `null`. A missing field stays unknown.

In the park, the first `chute.crossings` map has a gap for one partner and two bad crossings of another.
The first three `post.depth` maps walk past the horizon, leave an unresolved branch and prove a finding despite
an unresolved branch. These drawings come from the module's operations and the schema's links.
Ordinary maps must pass schema validation. With `--faulty`, fuzz checks for stops, repeatability and differences
on maps with schema findings. Try `frame_posts.py` to count three written entries even when one target is missing.

## Which numbers do my examples protect?

Changing `mm(300)` to `mm(299)` on line 17 of `post_clear.py` left every example green. Case 3 against the original
put **two posts 299.5 mm apart**. The original found both too close. The changed rule found nothing.
Try `uv run lox fuzz tests/park/rules/post_clear.py --skip ids` to see the missing examples on the original.
This skips a separate tie between frames that both versions have.

Python and TypeScript record numbers from executable expressions, including helpers. For every three cases around
settings, fuzz tries another number from either version, half a unit and one unit either side, then equality.
A length keeps its written unit. Counts guide whole fields, link lists and populations (up to 12 rows per kind).
For fractional shares it also tries half and one percentage point either side, using numeric fields and the gap
between two lines with a small relative slope. Discrete values use representable neighbours. Coordinates snap to the map grid.
Look for unreached numbers and increase `--cases` on long rules. Rust and older modules without source numbers
say so. Their declarations and any numbers supplied by the other version still guide the search.

On a valid run without `--against`, fuzz changes one compiled number at a time in private copies of the module
and runs the existing examples both ways. It tries plus and minus one unit (one percentage point for a fraction).
The compiled declaration stays fixed. If a number also sets reach or horizon, try the source edit to check the new declaration.
**No example touches** means both changes passed. **Partly covered** lists a surviving change on just one side.
Where a generated map distinguishes the answers, fuzz reduces it and prints an Example expecting the current
answer. Check that answer before pasting. The diagnostic is advice and leaves the exit code alone.
On the 299 mm copy it points to line 17 and suggests the same two posts. Pasting that Example catches a change
back to 300. Only the author or a reference can say which value is right.

## Read a failure

`--skip ids` drops one check. Repeat the option or scope it to one rule with `--skip post.rope=ids`.

| Check | What would explain a difference |
| --- | --- |
| Stop | A valid rule must finish. Check declared reach and the allowed step budget. Stops always count, including intentional traps in test fixtures. |
| `repeat` | A second judgement in reverse order on the same instance exposes retained state. A rule's answers must survive this. |
| `rows` | Reversing the tables preserves explicit link order. An input that uses row order to mean priority needs an explicit priority field. |
| `ids` | A tied nearest neighbour or a reverse link can use lexical order. Literal IDs in exceptions stay fixed. When a rule uses `precedes`, renaming preserves lexical order so the same end owns the pair. A different missing neighbour named in the same gap is ignored. |
| `pieces` | Checked workers receive a complete snapshot and reply in reverse order. Missing evidence can explain a difference in production. A hole here is a failure. Check `split` for actual multi-piece maps. |
| `edit` | The host warms its cache, replaces a row and compares with a fresh load. An edit history may matter to a different application. Snapshot rules must agree. |
| `omit` | Withholding a field or height may create a gap. A finding and a pass must never swap. A rule explicitly testing data completeness may intend this. Counts of wholly absent columns have no per-row verdict. |
| `selected` | When two subjects each call `precedes` on the other, judge each end alone on the complete map. Every observed pair key needs an answer. Selecting only the later end normally gives `owner_not_selected` on the earlier end's key. Directed emissions alone carry no such obligation. |
| `window` | Every explicit passing key in a [covered part](../contract.md#map-coverage) must still pass on the whole map, including repeats. Losing verdicts to `outside_coverage` is fine. A false completeness claim can create a contradiction. |

For a selection failure, the Example shows the whole map. Keep the selected ID too. Reproduce the selection with
`Judge.some` on the same rows. One ownership gap covers all crossings of that pair. A gap at a single station
leaves other stations independent. The report counts single-end runs under `selected` and ownership gaps separately.

Windows cut through vertices, including at the date line. Fuzz keeps rows touching or crossing the outline,
enclosing areas, unlocated rows and linked targets. It can keep extras. Check `window_smaller` for actual subsets,
`window_touches` for rows with vertices on the edge, and `window_passes` for passing comparisons. An empty return
contributes no passing key. A window failure gives the full Example and the partial JSON map with its `covers` header.

Moving a drawing can change rounding or bearings. Reversing a line exchanges its ends and may reverse a slope.
Neither is assumed safe. The report lists untried checks, unmatched exception selectors and unseen sides of compiled
`if` and `br_if` instructions. A separate copy records these on original cases. Locations can include compiler checks.
Optimised-away conditions are invisible. Consider an example for each missed side.

## Compare versions

Use one rule ID and schema. For example, add `--against tests/park/rules/post_rope.rs` to the first command.
Both get the same map. Comparison preserves repeated keys and crossing stations. It checks measured values,
explicit passes, gaps and absent columns. An exact reading differs from a lower or upper bound at the same value.
A command receives one JSON [row map](../README.md#a-map) on stdin per invocation and has up to three seconds.
It returns just findings on stdout, either an array or an object containing `findings`.

```json
[{"key":"post.rope/t3_1","measured":18000,"unit":"mm"}]
```

Omitting the unit uses the main limit's unit. Only lengths get a tolerance. A failed command or malformed output
makes the run incomplete. To accept a deliberate change, copy the exact reported differences into a JSON array
and pass `--differences intended.json`. A different value on the same key still fails.

```json
[{"key":"post.rope/t3_1","actual":[["mm",18000]],"expected":[["mm",19000]]}]
```

## What the park caught

`uv run python tests/fuzz_faults.py` makes fifteen private changes and checks a clean control for each.
Times include CLI startup, judgement and reduction, excluding compilation and controls. Seed 1 allows 64 maps
per rule and 256 for the literal change, skipping the pre-existing ID tie for both copies of `post.clear`.

* With `--against`, **15/15 in 6.060 s**. Case 0 caught all four new faults. The short walk stopped at three
  levels despite a declared horizon of four. Declaring three outright would fail the range check before fuzzing.
* Without it, **8/15 in 14.497 s** violated invariants. The original five were short reach, first neighbour only,
  unknown taken as none, row order and retained state. Renaming exposed a return after the first partner gap.
  Removing a height exposed a rule keeping only the worst crossing. Selecting one post exposed double ownership.
  The line 17 warning is separate. Both versions lack the boundary example.

The Python, TypeScript and Rust versions of ten park rules agreed on **1,280 comparisons** at seed 1. The runs
used `--skip post.clear=ids` for the tie above and `--skip chute.surveys=omit` because that rule deliberately
reports missing heights. The three versions of `frame.posts` also agreed on 128 comparisons with `--faulty`.
Running `post.pair` separately in each language gave 280 single-end checks and 207 ownership gaps. No pair
went silent.

### Earlier park sweep before format 3

Across 60 park sources, 3,031 maps produced **3,016 window comparisons**. The windows contained 2,438
explicit passes and 788 coverage gaps. They were smaller on 491 maps and kept 4,576 rows with a vertex on
the tested edge. No pass was contradicted. Fuzz reached all 21 exception entries and 978 of 1,786 compiled
branch outcomes. Of 40 source numbers tested against examples, 11 could change in either direction unnoticed.

`slide_early.ts` deliberately fails compilation. The 100-million-iteration `post.counts` fixture exceeded an
extended 1,100 s run. Three independent batches of the same seed and case indices completed all 64 maps.
The branch probes exhausted their own allowance on 22 of those maps.

* Fuzz found the deliberate stops in `post.doubles`, `post.stops` and `post.fills`, and the retained state in
  `post.keeps`. The count in `slide.total` now leads to another known stop in all three languages. One slide,
  four links to the same post, and the rule asks its measurement to repeat −1 times.
* In all three languages IDs changed the rope length, swapped the pins in `post.passage` and switched
  `post.clear` between a finding and a missing-link gap. With `ids` skipped on those reruns, 32 comparisons
  with Python agreed on 64 maps each. The other two agreed on 19 maps each before `slide.total` stopped.
* Besides the 300 mm search, the examples for `chute_steep.py` accepted 0 and 2 mm for the minimum run of 1 mm
  on line 23. Both suggested Examples passed at 1 mm and together rejected both changes.
