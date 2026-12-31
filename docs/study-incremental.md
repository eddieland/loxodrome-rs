# What can one moved post change?

On a million posts, moving one changed four answers. Python repeated
five judgements, then combined **2,020,000** saved answers. Only four
had anything to add. Skipping empty contributions cut the wait for a
complete report from **944 to 305 ms**. For a caller using only
`Live.change`, the same edit took 307 and 305 ms. No clear gain there.

## From edit to report

Two short slides share every hundredth post on a 1,000-column grid.
Move P0 and a random sample of other even posts (seed 42) east, from
3.34 m to 22 cm west of their next neighbour. Both posts fail
`post.clear`. On a support, both slides also fail `post.near`.
Each move repeats one `post.strip`. The strip stays simple.

| Posts | Moved | Judged again | Changed | Report alone, ms | Edit through report, ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100k | 1 | 5 | 4 | 76 → 0.04 | 106 ± 10 → 29 ± 2 |
| 100k | 100 | 304 | 204 | 78 → 0.17 | 129 ± 26 → 34 ± 2 |
| 100k | 10,000 | 30,424 | 20,424 | 129 → 28 | 1,735 ± 197 → 1,259 ± 264 |
| 1M | 1 | 5 | 4 | 643 → 0.04 | 944 ± 24 → 305 ± 18 |
| 1M | 100 | 306 | 206 | 763 → 0.23 | 1,133 ± 48 → 295 ± 5 |
| 1M | 10,000 | 30,408 | 20,408 | 829 → 30 | 2,566 ± 533 → 1,483 ± 78 |

Main `34ccfbbf` → prototype. Total is `Live.change` plus `Live.outcome()`,
excluding printing. Median ± median absolute deviation of nine edits,
restoring positions between them. Large batches varied considerably.

Each judgement starts one rule on one row. “Changed” counts differences
in any saved field with pass and skip recording off. At 10,000 moves,
Live already skipped 98.5% of judgements on a million posts. An
unchanged answer may still need checking. An empty answer contributes
nothing to the combined report.

### Before the report on main, in milliseconds

| Posts | Moved | Rows and links | First search | Module starts | Selection and judging |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100k | 1 | 2.4 | 27 | 0.21 | 0.8 |
| 100k | 100 | 2.7 | 24 | 0.17 | 13 |
| 100k | 10,000 | 30 | 26 | 0.19 | 1,566 |
| 1M | 1 | 22 | 281 | 0.21 | 0.9 |
| 1M | 100 | 26 | 310 | 0.16 | 15 |
| 1M | 10,000 | 65 | 311 | 0.21 | 1,327 |

Separate medians. One extra `judge_near` after `Map.change` builds
the tree. Starts cover `Asked._start` for rules with measurements.
Judging includes collecting answers and updating readers.

## What the map keeps in memory

One start per size on main. Each cell gives **ms / process RSS in MiB**
after the step. The last two rows are separate sweeps on the open map.

| Step | 100,000 | 1,000,000 |
| --- | ---: | ---: |
| Read JSON, input string still held | 220 / 147 | 5,326 / 1,122 |
| Release input, time first search | 24 / 141 | 287 / 1,053 |
| Load strip measurement with its judge | 205 / 149 | 146 / 1,061 |
| Start its instance | 0.32 / 149 | 0.32 / 1,061 |
| Judge all three rules once | 2,025 / 150 | 13,932 / 1,063 |
| Initialise Live with answers and reads | 6,034 / 299 | 52,187 / 2,582 |

Opening peaked at 162 / 1,324 MiB. The tree reused freed space.
In a separate run the map added 15 / 134 MiB and the tree 5 / 40 MiB
to native allocations (glibc `mallinfo2`, `uordblks + hblkhd`).
RSS grew by at most 4 MiB between entering and leaving `outcome()`.
Both versions still held about 2.5 GiB with a million posts.

### Keep the reads of an empty answer

`Judge.again` checks one subject and gives its reads. Live uses the same
engine one job at a time, choosing previous readers, possible neighbours
and arriving rows. An edit still expires temporary handles. Measurements
start again on the first call of their rule.

Rust now returns reads separately and skips JSON for empty answers.
Python keeps every answer in `live.said` and indexes those with findings,
gaps, missing-column counts, recorded passes or skips. A deletion or
retry removes the old entry first. Order and repeated keys survive.
Schema findings and absent tables still come from the map.

At each of **8,192 edits**, the [walks](../bench/incremental_walk.py)
matched every report field from a fresh map and `Judge.all`. They added
1,924 rows, moved 12,722 and deleted 1,906. Of the writes, 1,356 named
link targets.
Only one net could have dangling links, keeping diagnostic row numbers
identical. We added `post.entries`, `post.pair` and `post.tether` for
these walks, recording passes and skips only on seed 42. All six large
cases also matched fresh runs. Restoring positions cleared the reports.

### Where it does not help

For `post.load` alone on 100k posts, recording passes indexed every
answer. Report times were 53.4 ms before and 53.8 ms with the index
(11 comparisons in alternating order). The dictionary cost 5 MiB.
With passes off, 1,000 entries contributed and 37.5 ms fell to 1.5 ms.

Next, keep the tree and search a second, smaller tree for replacements.
Exclude old positions and deletions. Rebuild when too many ids change or
a search loses evidence of completeness. The prototype spent 282 ms
on its first search after one move at a million posts. That caps the
possible saving. Rows and links would still cost 23 ms.

### Repeat

Linux x86-64, EPYC 9V74, four-CPU quota, Python 3.12.14, Rust nightly
6f5af70d5. Run the [driver](../bench/incremental.py) at `f7d221e`
(benchmark only) and this branch in separate processes. Run the two
walks on this branch.

```sh
export CARGO_PROFILE_RELEASE_LTO=false
make measures
uv run --locked python -m bench.incremental 100000 9
uv run --locked python -m bench.incremental 1000000 9
uv run --locked python -m bench.incremental_walk 4096 42
uv run --locked python -m bench.incremental_walk 4096 43 --no-record
```
