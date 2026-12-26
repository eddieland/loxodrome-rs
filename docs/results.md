# What a rule may answer

In the [invented park](../tests/park/results.json), slide L stands on R and T. Its age group is unknown. The two distances could break the limit for toddlers. The first gap reads

```json
{"rule":"post.near","key":"post.near/L/R","subjects":["L","R"],"reason":"missing_value","about":"age_group"}
```

The other key is `post.near/L/T`. Read `key` and `subjects` in both arrays, including under `tried`. The judged thing comes first, then the other end if known, then extra names. An absent target with a known id still has a name. Keep repeated occurrences. In Arrow use `status` to distinguish findings, gaps and counts for absent columns.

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
