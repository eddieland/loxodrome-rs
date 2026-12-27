# What a rule may answer

In the [invented park](../tests/park/results.json), slide L stands on R and T. Its age group is unknown. The two distances could break the limit for toddlers. The first gap reads

```json
{"rule":"post.near","key":"post.near/L/R","subjects":["L","R"],"reason":"missing_value","about":"age_group"}
```

The other key is `post.near/L/T`. Read `key` and `subjects` in both arrays, including under `tried`. The judged thing comes first, then the other end if known, then extra names. An absent target with a known id still has a name. Keep repeated occurrences. In Arrow use `status` to distinguish findings, gaps and counts for absent columns.

## When a finding disappears

**An ordinary whole-map report cannot prove a fix.** The [park test](../tests/test_nightly.py)
gets the same report for a pit with 300 mm of sand, a pit that was removed,
and a mat for which the rule returned nothing. A list of counts per rule
would still let one pit take the place of another. Even coverage by first id
cannot say which link or emitted target passed. The [piece
report](../contract.md#checked-pieces) has job statuses, at that coarser level.

The smallest addition for a cross-host report would be an optional
`passed` list beside `findings` and `gaps`, including in `tried`. Use the
exact comparison keys, including both ends or the emitted target, with
repeats. Publish them only when the rule finishes. A skipped call, an empty
search and a measurement cancelled by a later gap supply no such key.
Counts of passing comparisons then follow from the list. To check coverage
of an expected population you still need its inventory and which jobs ran.

Python can already save part of this evidence. On a fresh judge use
`judge.all(record_passes=True).passed`. It records direct returns that
`judge_measured` compared and passed, including links. The engine gives
the host no per-target success signal for emissions. A replay can also
skip the Python call. The [nightly example](in-and-out.md) keeps ambiguous
disappearances in `gone`. It marks only a unique prior finding with a
matching active pass under unchanged terms as `fixed`. Schema findings
have no corresponding rule pass.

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
| Whole map | `crs`, `unreadable_map`, `invalid_json`, `invalid_map`, `invalid_header`, `unknown_kind`, `invalid_table` |

A valid outline supplies its first vertex as `at`. Without a trusted drawing this
field is null. Rejected rows stay out of the live columns.
An invalid survey, unknown declared unit or missing required whole number is recorded against
that column on a live row. Read the one-based source `row` on these findings too. A dependent gap has reason `schema` and names
the finding by `cause`. Only map refusals appear under `problems`.
