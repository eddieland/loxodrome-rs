# What a rule may answer

In the [invented park](../tests/park/results.json), slide L stands on R and T. Its age group is unknown. The two distances could break the limit for toddlers. The first gap reads

```json
{"rule":"post.near","key":"post.near/L/R","subjects":["L","R"],"reason":"missing_value","about":"age_group"}
```

The other key is `post.near/L/T`. Read `key` and `subjects` in both arrays, including under `tried`. The judged thing comes first, then the other end if known, then extra names. An absent target with a known id still has a name. Keep repeated occurrences. In Arrow use `status` to distinguish findings, gaps and counts for absent columns.

For a map with [a survey window](coverage.md), `outside_coverage` names the table in `about`. A missing table gives `missing_table`. An unknown forward field affecting a reverse list gives `unknown_incoming` about the source id. A comparison that runs outside coverage contributes no key to `passed`, whether judged whole or in pieces.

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
| Command | `lox judge . --json --record-passes` or `lox-judge --record-passes …` |
| Rust | `report_recording(schema, rows, rules, profile, true)`, `report_open_recording(rules, profile, true)` or `rule.all_recording(true)` |
| Page | `judge(layout, rows, modules, { recordPasses: true })` or `rule.all({ recordPasses: true })` |
| Pieces | Use `record_passes=True` in Python, `{ recordPasses: true }` in JavaScript or `pieces.record_passes(true)` in Rust on every participant before cutting, working or joining. |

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

Call `emit(other, measurement)` once per other thing and finish with the ordinary empty return. Each measurement gets its own value, place, shown places and names. Its key adds the target after `@`, as in `post.room/P@A`. A repeated target or mixing emissions with a single return stops the rule. A gap raised by the rule cancels the pending measurements for that call. Uncertainty in a comparison affects only that measurement.

To read any key, split once at `@`, then split each side at `/`. The left side gives the rule and judged ids. The right side gives the targets. A missing right side means no targets. Keep empty fields. Decode each part once, replacing `%2F` with `/`, `%40` with `@` and finally `%25` with `%`. That keeps the link `post.near/A/B` distinct from the emission `post.near/A@B`.

Two alternatives lose information. A list of bare values cannot say which thing or place to mark. Numbering by loop position gives a different neighbour the key after an edit or a change of search order.

## When measurement fails

A checked zero divisor, negative square-root input or nonpositive logarithm input gives an `arithmetic` gap. Use the checked helpers described in the [rule guide](../AGENTS.md#more-than-one-answer). A bare Python `ValueError` invalidates the interpreted rule. The author can give `cannot_measure` for another local reason. Both gaps mean no verdict. Bad indices, overflow, malformed answers, exhausted budgets, panics and arbitrary traps still invalidate the entire rule.

## Which limit broke?

A finding means every possible setting breaks at least one limit. Prefer a
limit that always fails, then declaration order. `limit.certain` says whether
that named limit always breaks. `limit.alternatives` lists the other limits
that can break. Severity is the highest among actual failures. See the
[ride that fails either way](numbers.md#when-the-flag-is-missing). A gap
from a comparison names a selector that can change the verdict by itself.

## Keep the limit in the engine

There may be two ends, several possible exceptions or an off switch. Reading a limit would make the measurement, candidates and dependencies vary with the profile. [Post room](../tests/park/rules/post_room.py) searches the full allowed range. Raising the minimum from 1500 to [1800 mm](../tests/park/room.toml) adds C at 1659 mm. A and B still measure 498 and 995 mm.

The live cache keeps verdicts and dependencies. Passing measurements are discarded. A map edit replaces all results for each affected first thing using recorded reads and reach. A profile change needs fresh judgements and piece plans.

For settings review on an unchanged whole map, [opt into retaining measurements](numbers.md#when-to-run-again). This keeps every candidate, including passing ones, with its target, readings, names and coordinates. Replaying the comparisons can turn a pass into a gap or resolve a gap. A gap returned by the rule itself still cancels pending emissions, and the cache retains that gap.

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
| Link | `invalid_link`, `wrong_link_kind`, `missing_target` |
| Whole map | `crs`, `unreadable_map`, `invalid_json`, `invalid_map`, `invalid_header`, `invalid_coverage`, `unknown_kind`, `invalid_table` |

A valid outline supplies its first vertex as `at`. Without a trusted drawing this
field is null. Rejected rows stay out of the live columns.
An invalid survey, unknown declared unit or missing required whole number is recorded against
that column on a live row. Read the one-based source `row` on these findings too. A dependent gap has reason `schema` and names
the finding by `cause`. Only map refusals appear under `problems`.
