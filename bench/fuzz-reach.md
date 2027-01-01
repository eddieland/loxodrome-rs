# What `lox fuzz` finds in the park

Copy [the driver](fuzz_reach.py) to the main checkout too. In each checkout, run
`pnpm install --frozen-lockfile` and `make own-measures use=tests/park`, then

```sh
uv run --locked python bench/fuzz_reach.py
uv run --locked python bench/fuzz_reach.py --slips
```

Both runs compare a changed rule with its original. A hit requires an `against`
difference. We count maps through that first difference, charging 64 for a miss.
The driver rejects incomplete searches, refused maps and unrelated failures.

## Changing a number

These 40 checks change a number in a condition, 39 by one. They measure how
closely fuzz can approach a known limit. Each uses seed 1.

| Revision | Hits | Maps | Search time | Correct rule, 64 maps |
| --- | ---: | ---: | ---: | ---: |
| Main `fab58a8d` | 8/40 | 2,154 | 31.110 s | 1,000.6 ms |
| Branch `a66d063` | 29/40 | 1,016 | 17.040 s | 1,064.1 ms |

Search time sums the median of three runs per pair, including reduction and
excluding builds and loading. The correct chute rule ran against itself seven
times. Its median changed by +6.3%. Four further runs of `--control-only` per
revision, alternating which ran first, gave medians of 957.45 and 953.25 ms
(-0.4%).

## Editing a rule

Each family has three Python slips, each run once on seeds 1 through 5.
The last two rows split the same 120 searches by source. Eighteen edits
change an existing park rule. Six small guards cover two inclusive limits,
three setting mix-ups and one early rounding.

| Slip | Main hits | Branch hits | Main maps | Branch maps |
| --- | ---: | ---: | ---: | ---: |
| Wrong unit | 15/15 | 15/15 | 88 | 88 |
| Strict or inclusive | 5/15 | 15/15 | 658 | 78 |
| Wrong setting | 15/15 | 15/15 | 140 | 140 |
| Forgotten link | 15/15 | 15/15 | 25 | 25 |
| Start for end | 11/15 | 11/15 | 296 | 296 |
| Maximum or minimum | 15/15 | 15/15 | 236 | 236 |
| Rounded too early | 10/15 | 10/15 | 362 | 362 |
| Missing `not` | 15/15 | 15/15 | 15 | 15 |
| All slips | 101/120 | 111/120 | 1,820 | 1,240 |
| Existing rules | 86/90 | 86/90 | 720 | 720 |
| Small guards | 15/30 | 25/30 | 1,100 | 520 |

The gain is narrow. Fuzz found 21 of 24 slips on at least one seed on main
and 23 on the branch. All ten extra hits came from two small guards with
inclusive limits. On the existing rules the results and map counts were
unchanged. Neither set lost a hit that main found. The 120 searches took
43.68 s on main and 35.24 s on the branch.

Rounding too early accounted for five of the nine misses. In case 21, a
slide 124.75 cm long passes `length < 125` and fails `round(length) < 125`.
A drawing strictly between the rounding midpoint and the limit would
expose it. The other four misses changed which end of a chute the rule
uses to find the nearest pit border.

## Checking the map schedule

[Comparison targets](../docs/fuzz.md#how-a-comparison-becomes-a-drawing)
can change the second row of at most five existing maps. They add no cases.
The 11 missed number changes involve micrometre distances, products of
two readings, lists of survey points or falls, and Rust arithmetic.

Two separate replays compared every generated map and the first disagreement
with main. Reassigning a chute run in a tuple before checking 1200 mm against
1201 mm gave 20 hits in 20 seeds. Changing `chute.end()` to `chute.start()`
in the call to `border_nearest` in `chute_enters.rs` gave 42 hits in 150 seeds.
Both map streams matched main on every seed.

Of the 130 independently compiled module pairs across the two sets and the
control, 68 matched byte for byte. The other 62 differed only in `lox.literals`.
