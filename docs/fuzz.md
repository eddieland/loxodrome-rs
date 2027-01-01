# Renaming two frames shortened a rope by a metre

One post carried a net and a slide. Both had an end equally close to it. `post.rope` followed the first one in ID order.
The same drawing needed **19 m** under one set of names and **18 m** under another. Version 2 takes the longer frame on a tie and uses geometry to break equal lengths. From the root of a
[checkout with the build tools](../CONTRIBUTING.md#build-and-test), check the repaired rule.

```bash
uv run --locked lox fuzz tests/park/rules/post_rope.py --seed 1
```

**On a cold build**, uv first builds the package. Then look for `Building` on stderr. Rust and the park's
custom measurements can take several minutes. Leave the default time alone. The **19 seconds** pay for
searching, reducing failures and checking examples. The clock starts at the first map and pauses between
rules for builds. Fuzz generates kinds and modules in a private temporary folder and removes it on exit,
including Ctrl-C and timeouts. A later invocation may need to rebuild them.

Version 1 failed case 3. Version 2 includes a reduced tie and should exit 0.
On an ID failure fuzz prints both answers and an `Example` expecting the original answer under the new names. Add any printed imports, paste the example beside yours
and run `lox try`. Check proposed gap reasons. For a stop, the example tentatively expects a pass. Keep
the exact rows with `--json` too. Drawings in metres cannot always reproduce grid rounding, a bad row
or an absent column.

For a finding on a line the rule made, look in the actual answer for
`constructed` (the vertices in order) and `at` (the pin). Both use integer
nanodegrees. Try `lox fuzz tests/park/rules/walk_middle.py --seed 17`.
A successful run shows coverage. A disagreement shows the answers.

## Try your own rule

```bash
lox fuzz rules/tree_load.py
lox fuzz . --seed 42 --cases 200 --seconds 60
lox fuzz rules/tree_load.py --against earlier.wasm
lox fuzz rules/tree_load.py --against 'cmd:python old.py' --reference-seconds 8
lox fuzz rules/tree_load.py --against 'stream:python compare.py'
```

Run from the folder where imports begin. Give a rule in `rules/`, its folder, the folder with `schema.toml`
or the schema itself. A folder takes one file per stem, preferring Python, then Rust, then TypeScript.
The wheel builds Python. Use a checkout for Rust, TypeScript and building custom measurements. A compiled
rule elsewhere takes `--schema path/to/schema.toml`. Only run trusted sources and commands. Fuzz can run
even when an example fails.

Ordinary generated rows supply a real target for every required forward link,
even on a branch the rule skips. Shrinking keeps the last required entry.
Deliberately faulty cases can still omit it or give an absent id.

By default fuzz tries the first **64 maps, seed 1** in order. Then, for each exception whose
first targeted case lies beyond those maps, it tries that case once, keeping its original index.
For example, a rule with 24 zone exceptions can reach all 24 in 67 maps, including the three
extra cases for the last three zones. An explicit `--cases` sets a hard limit.
Neither `--cases` nor `--faulty` adds extra cases.

The command divides the remaining time equally among the remaining rules in filename order.
Unused seconds go to the next rules. Read the share and the completed map count for each rule.
If the clock interrupts a judgement, the report keeps the counts saved before that call.
Other rules still run. To finish a short run, give that file alone with the same seed and raise `--seconds`.
If time expires judging a map, copy the printed shell line to save the exact rows, even for a cycle of
links. For a source file it also runs `try` on those rows. In `--json`, keep the rule's `seed`,
`last.index` (the zero-based case), `last.map`, `last.mode` and any `last.edit`. This can be a changed
or reduced map. To repeat all the checks, run the original fuzz command with the same seed and a
longer budget.

The clock can shorten the stream. The schema, modules, settings, options, seed and zero-based case number
determine each map. Reduction deletes rows and links, fields, list entries and vertices, then simplifies
values. It repeats until no such step keeps the failure or time runs out. Repeated links can share one target.

`--cases` sets the number of original maps to try. A schema finding on an ordinary generated map
skips that index. The next map keeps its original index and seed. Read `cases` for the number exercised,
`refused` for the number skipped and `first_refusal` for the first skipped index and schema finding.
Skipped maps contribute no checks, branch coverage or source-number probes. A refused window or
omission skips just that comparison and counts under `refused_checks`. Reversing rows or renaming
IDs must preserve validity. A schema finding after either change **fails** the check.
Reduction keeps the last valid witness when a smaller drawing is invalid.

A search without a failure is **incomplete** if more than half the original maps or more than half
the attempts at any one check are refused. An ordinary search is also incomplete if any exception
went unreached, even when most maps were accepted. The text report shows up to five missed
selectors, counts the rest and suggests a larger `--cases` value. In `--json`,
`exceptions.missing` lists every missed selector. If the schema refused maps, check
`first_refusal` too. Extra cases cannot make a forbidden zone ID valid.
A rule stop still fails, and a loader error still ends the search for that rule. With `--faulty`
the expected schema findings are part of the test.

* **Exit 0** means the search completed without a failure. Read advice and missed coverage too.
* **Exit 1** means a failure. The first one per rule comes with both answers and a proposed Example.
* **Exit 2** means setup failed or a search was incomplete. Check the other rules for failures too.

A reference finding can omit `at` if the subject has a vertex to use in the example.
An explicit `"at": null` means the finding has no pin, even if the subject has a drawing.
Add `"no_place": true` with that null to request a pinless example.
Fuzz checks that all ids in the key belong to kinds without geometry.
A pin at longitude and latitude zero is a real point. When a finding cannot be placed,
the command exits with 2 and explains why in the rule's `incomplete` field.
In `--json`, read `failure.map`, `failure.actual`, `failure.expected` and `failure.differences`
for the comparison. An empty `failure.example` means there is no example to paste.
The last map tried during reduction can differ from the failing map.

A rule can ask about missing data on purpose. For example, `chute.surveys` marks a crossing in need of a
survey. Leaving out a height changes a pass into a finding. **Advice** shows the two answers and gives
no Example for that change. If a finding disappears because the rule returns nothing, advice warns
that a fault goes unseen. If the rule substitutes zero and passes the same key, fuzz fails and proposes
an Example expecting a gap.
Swapping the pins of a gap in `post.passage` warrants one line of advice. The search continues.
At seed 61, case 32, renaming tied frames in `post.clear` changes which support list comes first.
Version 5 deliberately stops at the first unknown list. Fuzz reports the change between a finding and a `missing_link` gap. Neither order passes.
In the saved example `u0002` comes before `u0003`, so the rule reports 0 mm for `u0000` and never reads the second list for that post.
The same seed found repeated links to one post in `slide.offset`. Version 2 emits once per post.

## How maps are drawn

A small generator in the shared engine uses the compiler's reads, the checked piece plan's dependencies and both versions'
settings. One fixed-width random stream per case works for all three languages without installing Hypothesis or fast-check.
It tries both sides of the reach and limits, equality, exception selectors, choices, explicit none, omitted values,
unknown heights, repeated and empty links, touching and crossing shapes, endpoints, coincidences and the date line.
For a band it tries equality and both neighbours of **each** end, including shared values and local exceptions.
A selector written as `false` on an optional link or choice gets an explicit `null`. A missing field stays unknown.

### How a comparison becomes a drawing

Both versions can supply numbers. Python and TypeScript use the compiler's expressions.
When `lox-schema finish` or `finish-lines` finds the Rust file beside its settings, it reads
`judge`, constants and helpers it calls in that file. A Rust file constant can set a limit
directly, as in `const RUN: f64 = 800.0;`. For a calculated constant such as
`const RUN: f64 = 80.0 * 10.0;`, fuzz tries the individual numbers. Comments and
example drawings do not supply limits. Rebuild old modules for this guidance.
Settings still work without source.

Fuzz tries equality and both sides of a comparison in the unit the rule uses. It can follow a
local reading through addition, subtraction, multiplication and division by a constant.
The same calculation works with the limit on the left.

| Check in the park | What fuzz draws |
| --- | --- |
| `chute.length().count("mm") / 10 < 80` | Runs of 805, 795, 810, 790 and 800 mm. |
| `2 * slide.length().count("mm") < 900` | Runs around 450 mm, including a quarter millimetre either side. |
| `len(slide.posts) * slide.length().count("mm") > 800` | One entry and 800 mm, two entries and 400 mm, and neighbours of both. |
| `area(pit) < m2(30)` | A rectangle one metre high with width around 30 m. The same area is 3,000 dm². |
| `len(drops(chute)) == 3` | A descending survey with four vertices. With a length limit too, fuzz tries that fall on each stretch. |

Plain numbers also guide numeric fields, small populations and distances in millimetres.
Shares guide slopes. Names ending in `_um` or `_deg` guide micrometres or directions in degrees.
For a fine limit such as `chute.length().count("um") < 700000`, a single step on the map
grid can be about 110 µm. Fuzz tries short diagonals to get closer. Measured equality
still depends on the grid and the survey unit. Large drawings scale together to stay
within 20 km of the first vertex. Complicated expressions, including arbitrary products
of two readings, can still leave the search with just the individual numbers.
See [the search results for 40 wrong park rules](../bench/fuzz-reach.md).

In the park, the first `chute.crossings` map has a gap for one partner and two bad crossings of another.
The first three `post.depth` maps walk past the horizon, leave an unresolved branch and prove a finding despite
an unresolved branch. These drawings come from the module's operations and the schema's links.
Ordinary maps must pass schema validation. With `--faulty`, fuzz checks for stops, repeatability and differences
on maps with schema findings. Try `frame_posts.py` to count three written entries even when one target is missing.

## Which numbers do my examples protect?

Changing `mm(300)` to `mm(299)` on line 17 of `post_clear.py` left every example green. Case 3 against the original
put **two posts 299.5 mm apart**. The original found both too close. The changed rule found nothing.
Version 2 tests the search at 299.5 and 300.5 mm.

For every three cases around settings, fuzz tries another number from either version.
It draws half a unit and one unit either side, then equality.
A length keeps its written unit. Counts guide whole fields, link lists and populations (up to 12 rows per kind).
For fractional shares it also tries half and one percentage point either side, using numeric fields and the gap
between two lines with a small relative slope. Discrete values use representable neighbours. Coordinates snap to the map grid.
Look for unreached numbers and increase `--cases` on long rules. In JSON, a number's `count` and
`unit` describe the source. An optional `target` gives the corresponding map input. For the
division above, both 10 and 80 share the five drawings around 800 mm. Changing
either number can change the answer there. Each source location still gets its own
example check in Python and TypeScript. Rust source locations guide drawings only. Optimization can combine or remove the corresponding instructions.

For Python and TypeScript on a valid run without `--against`, fuzz changes one compiled number at
a time in private copies of the module and runs the existing examples both ways.
It tries plus and minus one unit (one percentage point for a fraction).
For file constants, fuzz edits the source and rebuilds the whole rule so the declaration changes too.
It reports only changes that compile. For `post.pair`, 1 m would fall short of the declared 1.5 m range.
Only the 3 m change survives. Fuzz skips file constants if given just a module. Rebuild older modules
to distinguish these constants from numbers local to a function.
**No example touches** means both changes passed. **Partly covered** lists a surviving change on just one side.
Where a generated map distinguishes the answers, fuzz reduces it and prints an Example expecting the current
answer. Check that answer before pasting. The diagnostic is advice and leaves the exit code alone.
On a 299 mm copy without the new examples it points to line 29 and suggests the same two posts.
Pasting that Example catches a change back to 300. Only the author or a reference can say which value is right.

## Read a failure

**Two passes can still disagree.** Suppose the closest posts to a
gate are A and Z at the same distance. A rule taking just the first
returns `gate.near/G@A`. Swap the names. A still sorts first but now
identifies the other post. After undoing the rename the passing key
is `gate.near/G@Z`. Both examples can have empty expectations.

For an `ids` failure, save `failure.map`, `failure.changed` and
`failure.undo` from `--json`. The last maps new names to old names.
If passing keys changed, `failure.hint` suggests what to check.
Compare both maps with the old checker, including the selected partners.
Ask which tie rule should hold. Keep the original failure even if you
run the remaining checks separately.

`--skip ids` drops one check. Repeat the option or scope it to one rule with `--skip post.rope=ids`.

| Check | What would explain a difference |
| --- | --- |
| Stop | A valid rule must finish. Check declared reach and the allowed step budget. Stops always count, including intentional traps in test fixtures. |
| `repeat` | A second judgement in reverse order on the same instance exposes retained state. A rule's answers must survive this. |
| `rows` | Reversing the tables preserves explicit link order. An input that uses row order to mean priority needs an explicit priority field. |
| `ids` | A tied nearest neighbour or a reverse link can use lexical order. Literal IDs in exceptions stay fixed. When a rule uses `precedes`, renaming preserves lexical order so the same end owns the pair. A changed pin or displayed name alone gets advice once per rule. A different verdict, partner in a key, reading, bound, limit or number of occurrences fails. |
| `pieces` | Checked workers receive a complete snapshot and reply in reverse order. Missing evidence can explain a difference in production. A hole here is a failure. Check `split` for actual multi-piece maps. |
| `edit` | The host warms its cache, replaces a row and compares with a fresh load. An edit history may matter to a different application. Snapshot rules must agree. |
| `omit` | Withholding a value may create a gap. A finding that becomes an explicit pass on the same key fails. For an omitted drawing with `near_drawn`, changing the population is intentional and the change gives advice. With ordinary searches a remaining breach can settle a judgement even when the omitted target no longer has its own pair key. For rules that use `knows`, `knows_height` or a check such as `height_um() is None`, fuzz gives advice with both answers if a new finding appears or the rule goes silent on a previous finding. Other rules fail on either change. Counts of wholly absent columns have no per-row verdict. |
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
`if` and `br_if` instructions. **Fuzz** measures the original generated cases. **Try** measures the rule’s
examples. Both run a separate copy, show the total near the top and print up to five missed sides.
Read `branches.missing` in `--json` for every location. When available, the location names the innermost
helper’s file and line. Several checks can come from one expression, including checks the compiler adds.
Optimised-away conditions are invisible. Consider an example for each missed side.

## Compare versions

Use one rule ID and schema. For example, add `--against tests/park/rules/post_rope.rs` to the first command.
Both get the same map. Comparison preserves repeated keys and crossing stations. It checks measured values,
decision and skip reasons, explicit passes, gaps and absent columns. An exact reading differs from a lower or upper bound at the same value.
### Compare with a command

Both command forms compare finding keys, multiplicities and readings or reasons. Write progress to stderr.
Use `--reference-seconds 8` to allow up to eight seconds per reply, including startup. The remaining
search budget always limits the wait. On POSIX a timeout or Ctrl-C ends the worker process group,
including children of the command.

With **`cmd:`**, fuzz starts the program for each map, writes one JSON [row map](geometry.md#a-map)
to stdin and closes it. The default limit is three seconds per call. Print an array of findings or an
object containing `findings`.

```json
[{"key":"post.rope/t3_1","measured":18000,"unit":"mm"}]
```

For a decision, give the literal reason instead of a measurement. Length tolerance
never applies to text. A difference lists each occurrence as `["fail", "survey missing"]`.

```json
[{"key":"chute.survey/C","reason":"survey missing"}]
```

With **`stream:`**, start once and read one JSON object per line, including during reduction. By default
a call can use the remaining search budget. Each request contains a fresh string `id` and the row map
in `map`. Echo that ID with `findings` on **one line**, flush it and read again. Exit successfully at EOF.
Copy [this Python example](../example/reference.py) and try it from the checkout.

```bash
uv run lox fuzz tests/park/rules/frame_posts.py --against 'stream:python example/reference.py' --cases 20 --seconds 60
```

For example, the reply to a map with ID `abc` and no findings is `{"id":"abc","findings":[]}`.
Extra output, a partial line, an incorrect ID or a timeout makes the run incomplete (exit 2).
If the pipe closes before a reply, fuzz names the command and retries the same map with a new ID
within the original time limit. It restarts at most once in the entire search.

### Allow a difference

Omitting the unit uses the main limit's unit. For lengths, `--tolerance-mm 1` is a good start when comparing with an old check.
Use `place.distance_to(frame)` for a clearance. For a post at `[0,14592]` and a frame from `[0,0]` to
`[10000,4000]` in nanodegrees, the clearance is **1499.478 mm**. The foot of `nearest` lies on a 0.1 mm grid.
Remeasuring to it gives **1499.540 mm**, which rounds up and misses the finding at 1500 mm.
Tolerance allows a difference between lengths on the same key. A missing finding still fails. A failed command or malformed output
makes the run incomplete. To accept a deliberate change, copy the exact reported differences into a JSON array
and pass `--differences intended.json`. A different value on the same key still fails.

```json
[{"key":"post.rope/t3_1","actual":[["mm",18000]],"expected":[["mm",19000]]}]
```

## What the park caught

[Read the six-seed review](fuzz-review.md) for each failure, advisory, example gap and incomplete run.

`uv run python tests/fuzz_faults.py` makes fifteen private changes and checks a clean control for each.
The following results predate the park repairs. Wall times include CLI startup, judgement and reduction, excluding compilation and controls.
Other builds were running. The test uses seed 1 and 64 maps per rule. The literal change got 256 maps
and skipped the old ID issue for both copies of `post.clear`.

**15/15 failed with `--against` in 9.748 s. Without it, 7/15 failed in 16.320 s.** The table names
the first check to fail. Advice and missing examples do not count as failures.

| Planted mistake | With `--against` | Without |
| --- | --- | --- |
| Include the wrong side of a limit | `against` | Missed |
| Declare too little reach | Stop | Stop |
| Take the first neighbour only | `against` | `ids` |
| Treat an unknown starting height as zero | `against` | `omit` |
| Depend on row order | `against` | `rows` |
| Read metres as millimetres | `against` | Missed |
| Forget an exception | `against` | Missed |
| Keep state between calls | `against` | `repeat` |
| Read the wrong end of a line | `against` | Missed |
| Count a pair twice | `against` | Missed |
| Change 300 mm to 299 mm | `against` | Missing boundary example |
| Stop after the first partner gap | `against` | `ids` |
| Keep only the worst crossing | `against` | `omit` advice |
| Stop a walk before its horizon | `against` | Missed |
| Give the pair two owners | `against` | `selected` |

The “unknown as none” copy now substitutes zero for the missing height. On case 36, withholding
the start height changes a 2,499 mm finding into a pass on the same chute. The proposed Example
expects `missing_height`. Returning nothing instead is tested separately and gets advice.

## Hunting a pass that should have failed

From the checkout run `make hunt` for the short pass, or `make hunt long=1`
for the full sweep. The latter rotates invented drawings by each whole
degree, moves them across the globe and checks a walk with 4096 points.
The [operation table](../bench/wrong-passes.md) describes the reference,
the precision of a comparison and the inputs still open.

`make hunt-grid` runs just the rational drawing checks with Rust and
Python 3.12 or newer. No Python package is needed. The larger commands
also use the usual Python, Node and WebAssembly builds. A failed grid
check prints its survey. For a disagreement between hosts see
`target/hunt/last.json` and the modules beside it. Run one sweep per
checkout so another run cannot replace that evidence.
