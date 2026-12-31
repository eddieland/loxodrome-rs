# What a rule may answer

In the [invented park](../tests/park/results.json), slide L stands on R and T. Its age group is unknown. The two distances could break the limit for toddlers. The first gap reads

```json
{"rule":"post.near","key":"post.near/L/R","subjects":["L","R"],"reason":"missing_value","about":"age_group"}
```

Each finding and gap gives `rule`, `key` and `subjects`. A link includes both known ends.
The other key is `post.near/L/T`. Read `key` and `subjects` in both arrays, including under `tried`. The judged thing comes first, then the other end if known, then extra names. An absent target with a known id still has a name. Keep repeated occurrences. In Arrow use `status` to distinguish findings, gaps and counts for absent columns.

A [decision](plain-checks.md#decide-without-a-number) can fail without a
reading. This is one entry in `findings` for an unsurveyed park chute.

```json
{"key":"chute.survey/C","rule":"chute.survey","version":1,"subjects":["C"],"at":{"lat_ndeg":0,"lon_ndeg":0},"reason":"survey missing","severity":"error","shown":{}}
```

Compare the literal `reason` on each occurrence of the key. Omit numeric
columns for these findings. A gap can also have a reason. Keep its array
separate because it says the rule could not decide.

Use `--record-skips` on judge or report to request `skipped` in both
the active and trial results. Each explicit skip has a key, rule, subjects
and reason. An absent list means it was never requested. Pass recording is
independent. A skip cannot prove a fix. Use `record_skips=True` in Python,
`recordSkips: true` in JavaScript or `Recording { passes: false, skips: true }`
in the Rust host. Keep the run to replay the same lists. Explain can also
show an explicit skip from the rule even without a saved list.

The text from `lox judge --text` gives each finding’s `at` in degrees, longitude first. An [unsigned permit](../tests/park/rules/permit_signed.py) says `no place`. Its JSON has `"at": null, "no_place": true`. Keep the key and reading in lists, comparisons and print. Draw no pin. A null `at` alone means the position is unknown, for example on a rejected drawing.
Use [`lox report`](report-file.md) for an offline list, map and printed inspection sheet.

For a map with [a survey window](coverage.md), `outside_coverage` names the table in `about`. A read that needs an absent table gives `missing_table`. An unknown forward field affecting a reverse list gives `unknown_incoming` about the source id. A gap contributes no key to `passed`, whether judged whole or in pieces.

If the chute table is absent, rules starting there have no chute to judge and give no gap.
Even on exit 0, check `report.get("missing_tables", {}).get("chute", [])` for their ids, including trial rules.
An explicit `"chute": []` gives no notice. Older reports lack this field, so check the original map for coverage.
In Python, `Judge.all`, `Judge.again` and the outcome of `Judge.some` from `said()` have the same notice in `missing_tables`, even if nothing could be selected.

## Which build ran?

Look up the rule id in `builds`, even for a stop or trial. Keep its `version`, the digest of the loaded `module` and, when built from source, the digest of the rule file (`source`). The latter ignores paths and excludes helpers and settings. Ordinary Rust builds trim local paths. Compiler versions, targets and debug information can change the module bytes. Use [`lox explain KEY --report run.json`](explain.md) to compare the available fields. Older reports may have none.

Source runs of `lox judge --json` include `map_digest` over the original map bytes. Keep the same file for `lox report --report run.json`. Even a whitespace edit changes the digest.
To preserve everything needed to judge again, [keep the run](keep.md) and compare it with `lox replay run.lox`.

## Try a candidate folder

Run two trusted Python projects against one snapshot. Each build can
generate kinds and apply Ruff fixes, just as on judge. Start where package
imports begin. A project using `from kinds import Post` runs inside its own
folder, so both can use the same names.

```sh
lox shadow park candidate --map park.json --text
lox shadow park candidate --map park.json --json > comparison.json
lox shadow park candidate --map park.json --html comparison.html
```

Only the active judgement sets the [exit code](#exit-codes-and-incomplete-runs).
A setup error in either folder gives 2. Check `incomplete` even on exit 0.
Read `active` and `candidate` for both full reports, including `builds`,
`tried` and each judge's `cli.exit`. The command records passes and skips.
It reads the original map once and keeps both reports in memory.
Use `--html FILE` (also `--out FILE`) for a printable offline page.
Open a key to see the observations side by side, including pins and
witnesses. The page can contain private map data.

In `changes` look up the whole escaped `key` and the `trial` flag.
Each side gives the observations with their counts. A version bump alone
leaves a finding `same`. A different reading, limit, reason or other evidence
makes it `changed`. A candidate finding can be `new` even when both totals
agree. Only matching recorded passes make a finding `gone`. They show what
the candidate decided about the same park. Nothing on the map moved.

A `gap`, a `skipped` check or a `stopped` rule gives no pass. Look for
`review` when a key disappears or repetitions cannot be paired safely.
Identical pass groups take no line. Check both sides for missing tables,
unmeasured rules and absent columns even when there are no keys to list.

### Count only findings outside a reviewed list

Write `accepted.toml` by hand and review its changes with the rules.
For example, slide B names P twice. Accept both occurrences up to the
observed 1493 mm against the 500 mm maximum.

```toml
[[accepted]]
key = "post.near/B/P"
limit = { name = "max_gap_mm", value = 500, unit = "mm" }
reading = 1493
count = 2
```

```sh
lox shadow park candidate --map park.json --accepted accepted.toml --json
lox judge park --map park.json --accepted accepted.toml --json
```

The list applies independently to each side. The full comparison and both
judge reports stay intact. Read `review.active` and `review.candidate` for
`accepted` and `outstanding` findings and `unused` allowances. Only an
outstanding regular finding on the active side gives exit 4. Stops and
refusals still take precedence. The command never updates the list.

With one folder, `lox judge --accepted` applies the same test. Read
`cli.review.outstanding` in JSON or use `--text` for the remaining list.
The original `findings` stay in the report. Both spellings of `--json`
give CLI metadata with this option. A kept run records the full judgement
without the allowances. Review needs the report in memory, so omit `--spill`.

* Copy the exact escaped key, limit name and value, and the finding's unit
  (empty string for a count). Include any nonempty `where` and any
  `comparison`, `break_at` or `round_to` fields from the limit.
* A third occurrence, 1494 mm, a different limit or a changed unit needs
  review. A reading of 995 mm still fits. Below a minimum, a smaller
  reading is worse. Each allowance covers only its side of the limit.
  Match the worst readings first, regardless of row order.
* For a decision without a number, give `limit = "decision"` and copy the
  literal reason into `reading`. Schema findings always count.
* For a band include `upper` in the limit. For a bound add the finding's
  `bound` to the limit. Copy any `certain = false` or nonempty `alternatives`
  too. In these cases only the exact reading matches. No entry covers a gap.
* Use a positive integer count. Combine duplicate entries. Use
  `accepted = []` for an empty list. Invalid files give exit 2.

## Judge only some rows

Load the rows to judge together with everything around them. Then choose
by table and map id, in Python only.

```python
judge.some({"post": ["A"]})
outcome = judge.said()[0]
```

Posts A and B stand 17 cm apart in the [test](../tests/test_choose_by_id.py).
`post.clear` gives one finding, on A, because of B. `judge.all()` also
reports B. Leave B off the map and the finding on A is lost.

| What you choose | What you get |
| --- | --- |
| An id that is not on the map, or stands in another table | `SchemaError` with every such id. Nothing is judged. |
| A table that the schema lacks, or a base kind such as `frame` | `SchemaError` with the tables. Choose under `slide` and `net`, as in the rows. |
| An id in a table that the map leaves out | Its name in `missing_tables`. The list of rules is empty if this rule starts elsewhere. |
| A row in a table where this rule does not start | Nothing, so one choice serves several rules. An empty outcome proves no pass. A [pair of two kinds](plain-checks.md#judge-a-pair) starts on the first. For `pairs(Seat, TrashBin)` choose the seat. |
| An id twice | One judgement. |
| A rejected row, also for an id claimed by two tables | The gap that `all` gives, with its `cause`. |
| A slide, for a rule on each of its posts | Every link of that slide. Choosing the post starts none. |
| Only the later end of a pair of one kind | A gap with `owner_not_selected`. Choose [both ends](#counting-and-choosing-one-end). |

Give ids as on the map, with their [table prefix](tables.md#when-each-table-starts-at-1)
and as text. Pass the same choice to the judge of each rule and combine the
answers with `Outcome.add`. `record_passes` and `record_skips` work as in `all`.
Each call reads all ids of the chosen tables, so choose many rows at once.

## When a finding disappears

**An ordinary whole-map report cannot prove a fix.** The [park test](../tests/test_nightly.py)
gets the same report for a pit with 300 mm of sand, a pit that was removed,
and a mat for which the rule returned nothing. A list of counts per rule
would still let one pit take the place of another. Even coverage by first id
cannot say which link or emitted target passed. The [piece
report](../contract.md#checked-pieces) has job statuses, at that coarser level.

Ask for **`passed`** when saving the run. Both the main report and
`tried` then contain sorted lists of keys. An empty list means no passing
comparisons. An absent list means the evidence was never requested.

| Where | How to opt in |
| --- | --- |
| Python | `judge.all(record_passes=True).passed` or `example.judge.judge(..., record_passes=True)` |
| Python edits | `Live(on, rules, record_passes=True).outcome().passed` gives the current keys after each `change`. |
| Command | `lox judge . --json --record-passes` or `lox-judge --record-passes …` |
| Rust | `report_recording(schema, rows, rules, profile, true)`, `report_open_recording(rules, profile, true)` or `rule.all_recording(true)` |
| Page | `judge(layout, rows, modules, { recordPasses: true })` or `rule.all({ recordPasses: true })` |
| Pieces | Use `record_passes=True` in Python, `{ recordPasses: true }` in JavaScript or `pieces.record_passes(true)` in Rust on every participant before cutting, working or joining. |

With the default rounding, `passed` gives the keys. To see what passed
and by how much, keep the run and [explain](explain.md) the whole key.
For example, on the playground map run

```sh
lox judge example/playground --map example/data/playground.json --record-passes --keep play.lox --json > play.json
lox explain 'swing.room/by-the-oak' play.lox --json
```

Judge exits 4 because another swing fails. Check every entry in
`occurrences` for its own `status` and `readings`. Here the reading
is 1218 mm. Keep the archive private as it contains the whole map.

The short list in `lox try` helps choose examples. For a rounded
limit, `map.nearly_fail` can show a reading before rounding. With
`Above("min_gap_mm", Length)` and an 800 mm limit, a clearance of 800.6 mm
appears as 800.6 mm on the short list. Explain the passing key in
the kept run to see the 801 mm used for the comparison.

For rules with a [full reading](numbers.md#full-readings), look for
`limit.comparison` in a finding and `pass_readings` beside `passed`.
Each pass has its key and all readings. Each reading says which
comparison it used. The measurement can be 1500.3 with unit `mm` even
when the limit is 1500. With no comparison field a quantity was rounded.
Counts are whole. The extra readings take memory only when recording.

At 1500 mm the [third slide](../tests/park/three.json) clears the post.
Look for `post.room/P%40%2F%25@C%2F%252F%40` in `passed`. Replay at
1800 mm and that same key moves to `findings`. Keep repeated links.
An empty search, a switched-off check and a measurement cancelled by a
later gap contribute nothing. A stopped rule loses all its keys.

The [nightly park](in-and-out.md) calls a disappearance fixed only when
every previous occurrence was an active finding and the same number of
passes comes back under the same schema, rule and settings. Schema
findings have no corresponding pass. To check coverage you still need
an inventory of expected checks and evidence of which ones ran.

### Cost on 100,000 rows

With recording off the engine skips construction and storage of pass keys.
With it on, budget for one string per passing comparison. A single post can
contribute many targets. Run [`python -m bench.passes`](../bench/passes.py)
from the checkout to measure the nightly rule on one open map with
100,000 passing pits, P00000 through P99999. The compact JSON list alone
takes 1,900,001 bytes. CPython 3.12.14 retained 6,500,984 bytes for the
list and its strings. Longer ids increase both figures.

On one Xeon Platinum 8573C CPU, `Judge.all` went from 379.7 ± 3.4 ms
to 469.5 ± 7.9 ms of CPU time with recording on, an extra 89.8 ms
(24%). These are medians and median absolute deviations for 11 runs
per setting after two warmups each, alternating order. The Python
extension used a release build with LTO off. Times include returning
the keys to Python and exclude opening the map and writing the file.

## One call, several measurements

Use `emit(other, measurement)` once per partner. Each value meets the limit independently. In Python, import `emit`, call `emit(other, Measured(value).at(place))` and finish with `return Measured.nothing()`. A missing answer while computing that argument still ends the call. To give each partner its own chance, put the reads inside the emission.

| Language | Read just for this partner |
| --- | --- |
| Python | `emit(other, lambda: Measured(height(other)).at(at))` |
| TypeScript | `emit(other, () => ({ value: height(other), at }))` |
| Rust | `RULE.emit_with(other, \|\| Ok(measured(height(other)?).at(at)))` |

On [this map](../tests/park/say-more.json) the [crossings rule](../tests/park/rules/chute_crossings.py) measures 1499 mm for B and lacks a height for A. It gives a finding on `chute.crossings/C@B#0:20000:0` and a gap on `chute.crossings/C@A#0:10000:0`, in either order of visits. A local gap has the same key and subjects as a measurement would, including any extra names. A rejected sample can still give `cause`. A missing column here gives a keyed `not_in_data` gap. A missing answer outside the callback cancels **all** pending answers for that call. Traps and invalid answers stop the rule. So do a nested emission, an empty callback result and mixing emissions with an ordinary measured return.

## Two places for one partner

Use `run.knows_height(place)` to check whether a survey has a reading there. For [two crossings](../tests/park/rules/chute_surveys.ts), pass the place along the first judged thing as a third argument to `emit` with a callback. In Rust write `RULE.emit_at(other, at, || Ok(measured(value).at(at)))`. The place supplied to the emission identifies the occurrence. The measurement's `at` is the pin to display and may be elsewhere. For one target in a call, supply a distinct place every time or omit it and emit just once. This includes gaps and passes. An unlocated duplicate, a repeated place or a place on the wrong thing stops the rule.

For example, `chute.surveys/R%23@S%23%25%2F%40#1:130000:0` identifies chute `R#` and frame `S#%/@`. [Split the key](../tests/keys.ts) in this order.

1. Separate the optional suffix at the literal `#`. It only occurs after a target. `#i` names drawn vertex `i`. `#i:lon:lat` names a position inside the segment starting at vertex `i`, with signed integer longitude and latitude in nanodegrees. Indices start at zero. Keep the segment even when the line visits the same coordinates twice.
2. Split the remaining string once at `@`, then split each side at `/`. The left gives the rule and judged ids. The right gives the targets. An absent right side means no targets. A trailing `@` names one empty target. Keep empty fields.
3. Decode each id exactly once (`urllib.parse.unquote` in Python). Replace `%23` with `#`, `%2F` with `/`, `%40` with `@` and finally `%25` with `%`. Thus `post.near/A/B` and `post.near/A@B` remain distinct.

A [table prefix](tables.md) is part of the id. Escape it together with the original id. In the [two-crossing test](../tests/test_say_more.py), prefix `ride#/@%` and id `B` give target `ride%23%2F%40%25B`. Two different `#` suffixes distinguish its crossings. The table report keeps the original `B` in `sources`. For pieces, send the resolved ids on the rows to keep the same keys.

Editing a third thing or reversing the order of a search cannot renumber these crossings. Changing the judged drawing itself can change a vertex or segment index. Keep repeated keys from separate judgements of a repeated link.

Two crossings along one segment can also round to the same pin. Keep
both occurrences of the key. The heights can differ enough that one is
a finding and the other a pass. Repeating the same crossing from the
list still stops the rule.

## A bound can settle the question

[Post depth](../tests/park/rules/post_depth.py) can follow one branch for three levels. Even if another branch is unknown, the longest is at least three. With a maximum of two, the finding gives `"measured": 3, "bound": "lower"`. With a maximum of three the same evidence gives a gap, naming the unfinished branch in `about`. At an explicitly declared stopping distance or depth the reason can be `horizon`. An upper bound works the other way. With a minimum of 1500 mm, an upper bound of 1499 fails and a lower bound of 1500 passes.

In Python, return `Measured(longest).lower_bound("missing_link", branch)`.
Use `upper_bound` when the rest can only lower the value. Declare `horizon=4` if you stop at four levels.

If a branch leads to a missing id in a windowed table, an inconclusive bound gives `outside_coverage` with the table in `about`. The [window tests](../tests/test_windows.py) move from a certain finding through a gap to a pass when the last corner arrives.

Read `bound` with `measured`. A missing field means the reported reading is complete. The same limit, severity and selector rules apply over all possible completions. See [declaring the horizon](numbers.md#bounds-and-horizons).

## Counting and choosing one end

[Frame posts](../tests/park/rules/frame_posts.py) uses `frame.written(Frame.posts)` to count the entries on the sheet. Repeats count. An explicit empty list gives zero. An absent list gives a gap. Following the list, including taking its length as things, still needs the destinations.

When frame `S` names `["P", "Q", "P"]` and `Q` has no row, the sheet gives
three entries. A rule can also read other columns on `S`. Following the list
as a whole on a complete map gives a gap about `Q` with `cause` set to `schema.missing_target/S@posts`.
With a window on `post` the same read gives `outside_coverage` about `post`.
Omit the entire table and the gap names `post` with reason `missing_table`,
even with `"world"`. Neither gap has a `cause` or a schema finding.
With P supplied, the [per-link rule](../tests/park/rules/post_near.py) judges `S/P` twice
and gives a gap only on `S/Q`. With complete source tables, the reverse
list at `P` contains `S` once. Adding
`Q` by an edit clears the schema finding. A wrong-kind target still rejects
the source. See [the same rows drawn and loaded](../tests/test_missing_targets.py).

[Post pair](../tests/park/rules/post_pair.rs) uses `post.precedes(other)`
when both directions find the same candidates and have the same limits and
exceptions. Only the earlier end reports. With `P` before `Q`, selecting only
`Q` in Python's `Judge.some` or `Judge.again` gives a gap on `post.pair/P@Q`
with `reason` set to `owner_not_selected` and `about` set to `P`. No pass is
recorded. Live edits and pieces cover a whole map. A neighbour across a cut
can be read, and its own job supplies its verdict. A lost owner job leaves
a delivery gap.

If the survey cuts off the search from `Q`, the gap is on `post.pair/Q`
with `outside_coverage` about `post`. The search cannot identify a missing
partner. If `P` is supplied and its search leaves the survey, that search
also gets its own gap. Neither case contributes a passing pair key.

## When measurement fails

A checked zero divisor, negative square-root input or nonpositive logarithm input gives an `arithmetic` gap. Use `square_root(value, thing)` or `logarithm(value, thing)` as described in the [rule guide](../RULES.md#more-than-one-answer). A bare Python `ValueError` invalidates the interpreted rule. The author can give `cannot_measure` for another local reason. Both gaps mean no verdict. Bad indices, overflow, malformed answers, exhausted budgets, panics and arbitrary traps still invalidate the entire rule.

In Python, import `NoVerdict` and raise `NoVerdict("cannot_measure", tree)` to decline a measurement.
Expect `no_verdict("B", "cannot_measure")` in an example.

When you set a [native step cap](../contract.md) with `--rule-steps`,
fuel exhaustion leaves one `budget` gap for the entire stopped rule.
Its empty `subjects` and key containing only the escaped rule id identify
the scope. No comparison survived. Keep all previous issues for this
rule open. Check `stopped` for the interrupted rule and call count.

## Which limit broke?

A numeric finding means every possible setting breaks at least one limit. Prefer a
limit that always fails, then declaration order. `limit.certain` says whether
that named limit always breaks. `limit.alternatives` lists the other limits
that can break. Severity is the highest among possible failures. See the
[ride that fails either way](numbers.md#when-the-flag-is-missing). A gap
from a comparison names the unfinished measurement if completing it could
change the verdict, or a selector that can change the verdict by itself.

## Keep the limit in the engine

There may be two ends, several possible exceptions or an off switch. Reading a limit would make the measurement, candidates and dependencies vary with the profile. [Post room](../tests/park/rules/post_room.py) searches the full allowed range. Raising the minimum from 1500 to [1800 mm](../tests/park/room.toml) adds C at 1659 mm. A and B still measure 498 and 995 mm.

The live cache keeps verdicts and dependencies. Passing measurements are discarded. A map edit replaces all results for each affected first thing using recorded reads and reach. A profile change needs fresh judgements and piece plans.

For settings review on an unchanged whole map, [opt into retaining measurements](numbers.md#when-to-run-again). This keeps every candidate, including passing ones, with its target, readings, names and coordinates. Replaying the comparisons can turn a pass into a gap or resolve a gap. A gap from a callback stays with its candidate. Bounds retain the reason and subject for a future comparison. A gap returned for the whole call cancels pending emissions and is itself retained.

## Schema problems

A schema finding has the same key, severity and judgement fields as a rule
finding. It counts once, even when several gaps point to it. Abridged park example

```json
{"rule":"schema.invalid_choice","key":"schema.invalid_choice/S@age_group","subjects":["S"],"kind":"slide","row":1,"property":"age_group","found":"big","expected":"one of toddlers, all","at":{"lat_ndeg":0,"lon_ndeg":0},"severity":"error"}
```

Use `rule` for a decision and `detail` for a person. In `found`, integers with
magnitude at least 2^53 use decimal strings so browsers can display their exact digits.
The engine uses the result key
builder above, with `schema.` followed by the code, the judged id and the property as
target. The key survives reordering of ordinary rows. When the id is missing or
ambiguous, append the kind and one-based row number to the available judged parts.
For an anonymous row in a later edit, another part identifies the edit, as in
`schema.invalid_id/slide/1/edit 2@id`. The reported row is local to the edit.
For example the two occurrences of post P in the [park comparison](bad-rows.md)
have keys `schema.duplicate_id/P/post/1@id` and `schema.duplicate_id/P/post/3@id`.
A fatal problem has no judged id. An unknown table has its kind as target.

| What failed | Codes |
| --- | --- |
| Row or identity | `invalid_row`, `invalid_id`, `duplicate_id` |
| Drawing | `geometry`, `height`, `required` |
| Property name | `unknown_property`, `reverse_property` |
| Value | `invalid_choice`, `invalid_text`, `invalid_boolean`, `invalid_number`, `missing_unit`, `invalid_unit` |
| Link | `required_link`, `invalid_link`, `wrong_link_kind`, `missing_target` |
| Whole map | `crs`, `unreadable_map`, `invalid_json`, `invalid_map`, `invalid_header`, `invalid_coverage`, `unknown_kind`, `invalid_table` |

A valid outline supplies its first vertex as `at`. Without a trusted drawing this
field is null. Rejected rows stay out of the live columns.
An invalid survey, unknown declared unit or missing required whole number is recorded against
that column on a live row. Read the one-based source `row` on these findings too. A dependent gap has reason `schema` and names
the finding by `cause`. Only map refusals appear under `problems`.

## Exit codes and incomplete runs

**Exit codes for `lox-judge` and `lox judge`**, first match wins.

| Code | What happened |
| --- | --- |
| 2 | Usage or setup error. Read stderr. |
| 3 | Map refused. Read the fatal problem in the JSON report on stdout, even with `--text`. |
| 1 | A regular rule was set aside. Check `stopped`. Other rules can still have findings. |
| 4 | At least one regular finding. |
| 0 | No regular findings. Check `problems`, `gaps`, `not_in_data` and [`missing_tables`](results.md) before claiming a pass. |

On [shadow](#try-a-candidate-folder), apply this order to the active side
after setup. On judge or shadow with `--accepted`, only outstanding
regular findings count towards exit 4.

Trial results in `tried` never set the status. A source that fails to build counts
as an active stop even if its settings request a trial.
For scripts use `lox-judge` or `lox judge --json` directly.
The `make judge` recipe treats 4 as a successful build.

The engine adds each broken promise once to `findings` with a `schema.` rule,
`key`, `subjects`, `property`, `found`, `expected`, `severity` and `detail`.
A rejected row includes its one-based source `row`. A gap caused by the finding
names its key in `cause`. A usable plan can still be measured after a bad survey.
A refused map has one problem with `fatal: true`. It keeps the code and key, with nulls for unavailable fields. All verdict lists are empty. See the [park comparison](bad-rows.md).

`--cost` shows how often each rule called each measurement and the cost of those calls.
