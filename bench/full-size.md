# One country on one machine

**Ten million things, sixty rules, 46.62 s and 3.90 GiB** on four CPUs
by quota. The original JSON run crossed a 12 GiB guard before judging 5M.
With packed input, shared workers and disk batches, 30M completed and
35M crossed the same guard while indexing. These are invented districts
with bounded networks. See the [nightly guide](../docs/large-maps.md),
[final sweep](#final-sweep) and [one percent changed](#second-night).

## Before changing the engine

**The first failure was at five million, while loading.** At one million
the process needed 5 GiB. At five and ten million I stopped the process
when its RSS crossed 12 GiB on a 16 GiB machine. Neither got as far as
connecting links. A straight line from one million suggests about 50 GiB
at ten million. That last figure is an estimate. There is no report or
rule timing for an interrupted run.

Linux x86-64, EPYC 9V74, four CPUs by quota, Rust nightly 2026-12-26,
release with LTO off. Native host at `aeb5d68` with clocks (`fb41bcf`).
One fresh process per cell in the size sweep, seed 42. Durations in
seconds. Load excludes links. Index time covers links and the spatial tree.
Report includes final sorting, assembly and pretty JSON output. Total also
includes Wasm compilation, examples, validation and teardown. CPU is user
plus system across threads. The RSS guard polls every 50 ms.

| Rows | Load | Index | 60 rules | Report | Wall | CPU | Peak MiB | Findings / gaps |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 100,000 | 3.531 | 0.022 | 0.746 | 0.005 | 4.805 | 4.787 | 538 | 1 / 3,000 |
| 1,000,000 | 10.481 | 0.306 | 7.968 | 0.062 | 19.703 | 19.882 | 5,088 | 6 / 30,000 |
| 5,000,000 | stopped | — | — | — | 20.110 | 20.018 | 12,300 | no report |
| 10,000,000 | stopped | — | — | — | 17.982 | 17.586 | 12,313 | no report |

At a million rows, reading took 53%, connecting and indexing 1.6%,
judging 40% and finishing the report 0.3%. A second fresh run took 3.30 s
at 100k and 25.97 s at 1M, with identical report bytes. Loading in
particular varied (1.55 and 16.86 s). Treat small differences with caution.

* The general reader holds the input string, a JSON value tree with an
  allocation per coordinate array, aligned input batches and growing map
  columns together. The map has grid coordinates and Earth-centred doubles
  for every vertex. The report keeps all answers until it can sort them.
* Projection can use more than one core. JSON decoding, link reversal,
  the spatial tree, the rule loop and sorting are serial. At 1M
  `post.clear` alone took 623 ms. A slow rule holds up every later one.
  The host caps guest fuel per call and in aggregate, but the aggregate
  allowance grows with the number of subjects. A stop discards all of
  that rule's output and lets the next rule start.
* Crossing two lines can test every pair of edges when boxes overlap.
  Measuring every vertex against every opposite edge also has a quadratic
  worst case. A search in a crowd can return the whole crowd for every row.
  Even with an index there can be quadratically many actual answers.
  Walking an entire connected chain afresh from each member is quadratic
  in visits, with more work for a linear seen-list. These districts have
  bounded networks. None of the timings measures a single giant component.

## Repeat

The [generator](full_size/park.py) writes ten paths, ten polygons along
them, 36 posts, 30 signs, two corners, four surveyed chutes, four pits
and four other lines per hundred rows. Paths have 10–200 vertices and
split and rejoin. Towns and isolated districts span about 1,100 by 880 km.
Three signs lack lettering measurements. The [builder](full_size/build.py)
takes 22 park rules and writes 38 short rules and their examples under
`target/full/country`. The host runs the examples in both orders.
The oracle checks every planted key, all missing sign letters, trial
results, stops, missing tables and unexpected schema findings.

With seed 42, the path table alone has just over 41 million vertices
at 10M. The counts below include the other lines, polygon corners and
point positions. The polygons omit a closing copy of the first vertex.

| Rows | Path vertices | All vertices | JSON MiB | Packed MiB |
| ---: | ---: | ---: | ---: | ---: |
| 100,000 | 419,364 | 741,364 | 27.0 | 18.1 |
| 1,000,000 | 4,106,470 | 7,326,470 | 265.6 | 180.0 |
| 5,000,000 | 20,532,328 | 36,632,328 | 1,326.1 | 900.1 |
| 10,000,000 | 41,000,722 | 73,200,722 | 2,650.3 | 1,799.1 |

From the root, on Linux with the checkout toolchain, run the following.
The run command inside the loop produces a report and a log when the
map fits. Building modules and generating input are outside the clock.

```bash
export CARGO_PROFILE_RELEASE_LTO=false
uv sync --locked
.venv/bin/python bench/full_size/build.py
cargo build --locked --release -p loxodrome-host
for n in 100000 1000000 5000000 10000000; do
  python3 bench/full_size/park.py target/full/$n.json "$n"
  python3 bench/full_size/run.py target/full/$n.json target/full/base$n
done
python3 bench/full_size/table.py target/full/base{100000,1000000}.jsonl
```

### Baseline by rule

Wall ms / CPU ms / process high water MiB so far / share of elapsed time.
`links` is inside `load_including_links`. Each rule includes subject
selection and collecting its output. The clocks go to stderr. Individual
rules use thread CPU. Times rounded to 0.0 can be positive.

| Stage or rule | base100000 | base1000000 |
| --- | ---: | ---: |
| `setup` | 455.1 / 449.2 / 20 / 9.5% | 339.1 / 339.0 / 20 / 1.7% |
| `links` | 3.6 / 3.6 / 539 / 0.1% | 45.3 / 45.3 / 5088 / 0.2% |
| `load_including_links` | 3534.2 / 3530.3 / 538 / 73.6% | 10526.3 / 10724.9 / 5088 / 53.4% |
| `tree` | 18.1 / 18.1 / 538 / 0.4% | 260.6 / 260.5 / 5088 / 1.3% |
| `validation` | 0.3 / 0.3 / 538 / 0.0% | 6.0 / 6.0 / 5088 / 0.0% |
| `chute.band` | 21.2 / 21.2 / 538 / 0.4% | 251.5 / 251.4 / 5088 / 1.3% |
| `chute.crossings` | 11.1 / 11.1 / 538 / 0.2% | 138.6 / 138.6 / 5088 / 0.7% |
| `chute.enters` | 17.4 / 17.4 / 538 / 0.4% | 203.8 / 203.8 / 5088 / 1.0% |
| `chute.landing` | 3.0 / 3.0 / 538 / 0.1% | 30.1 / 30.1 / 5088 / 0.2% |
| `chute.shade` | 4.1 / 4.1 / 538 / 0.1% | 53.9 / 53.9 / 5088 / 0.3% |
| `chute.steep` | 23.7 / 23.7 / 538 / 0.5% | 260.7 / 260.7 / 5088 / 1.3% |
| `chute.surveys` | 5.0 / 5.0 / 538 / 0.1% | 59.2 / 59.1 / 5088 / 0.3% |
| `chute.turns` | 6.3 / 6.3 / 538 / 0.1% | 62.9 / 62.9 / 5088 / 0.3% |
| `frame.length` | 2.0 / 2.0 / 538 / 0.0% | 26.1 / 26.1 / 5088 / 0.1% |
| `frame.posts` | 1.9 / 1.9 / 538 / 0.0% | 18.5 / 18.5 / 5088 / 0.1% |
| `frame.sheet` | 2.1 / 2.1 / 538 / 0.0% | 20.1 / 20.1 / 5088 / 0.1% |
| `net.tested` | 2.9 / 2.9 / 538 / 0.1% | 30.4 / 30.4 / 5088 / 0.2% |
| `path.arrivals` | 5.2 / 5.2 / 538 / 0.1% | 55.2 / 55.2 / 5088 / 0.3% |
| `path.branches` | 4.7 / 4.7 / 538 / 0.1% | 45.6 / 45.6 / 5088 / 0.2% |
| `path.camber` | 4.2 / 4.2 / 538 / 0.1% | 43.7 / 43.3 / 5088 / 0.2% |
| `path.change` | 6.0 / 6.0 / 538 / 0.1% | 60.4 / 60.4 / 5088 / 0.3% |
| `path.chord` | 7.2 / 7.2 / 538 / 0.2% | 79.2 / 79.2 / 5088 / 0.4% |
| `path.crest` | 6.0 / 6.0 / 538 / 0.1% | 60.3 / 60.3 / 5088 / 0.3% |
| `path.detour` | 7.7 / 7.6 / 538 / 0.2% | 82.2 / 82.2 / 5088 / 0.4% |
| `path.grade` | 4.1 / 4.1 / 538 / 0.1% | 41.9 / 41.9 / 5088 / 0.2% |
| `path.headroom` | 4.2 / 4.2 / 538 / 0.1% | 42.3 / 42.3 / 5088 / 0.2% |
| `path.join` | 8.2 / 8.2 / 538 / 0.2% | 90.3 / 90.3 / 5088 / 0.5% |
| `path.lip` | 4.1 / 4.1 / 538 / 0.1% | 42.1 / 42.1 / 5088 / 0.2% |
| `path.network` | 9.3 / 9.2 / 538 / 0.2% | 92.9 / 92.9 / 5088 / 0.5% |
| `path.step` | 4.1 / 4.1 / 538 / 0.1% | 41.5 / 41.5 / 5088 / 0.2% |
| `path.stretch` | 5.2 / 5.2 / 538 / 0.1% | 52.0 / 51.8 / 5088 / 0.3% |
| `path.waymarks` | 6.4 / 6.4 / 538 / 0.1% | 63.1 / 63.1 / 5088 / 0.3% |
| `path.width` | 4.6 / 4.2 / 538 / 0.1% | 41.8 / 41.8 / 5088 / 0.2% |
| `pit.sand` | 1.7 / 1.7 / 538 / 0.0% | 18.0 / 18.0 / 5088 / 0.1% |
| `pit.sides` | 3.4 / 3.4 / 538 / 0.1% | 32.0 / 32.0 / 5088 / 0.2% |
| `pit.size` | 2.8 / 2.8 / 538 / 0.1% | 27.2 / 27.2 / 5088 / 0.1% |
| `post.apron` | 38.0 / 38.0 / 538 / 0.8% | 392.5 / 392.5 / 5088 / 2.0% |
| `post.capacity` | 16.9 / 16.9 / 538 / 0.4% | 160.0 / 160.0 / 5088 / 0.8% |
| `post.clear` | 59.3 / 59.3 / 538 / 1.2% | 623.3 / 618.9 / 5088 / 3.2% |
| `post.depth` | 18.1 / 18.1 / 538 / 0.4% | 176.5 / 176.6 / 5088 / 0.9% |
| `post.load` | 16.2 / 16.2 / 538 / 0.3% | 159.5 / 159.5 / 5088 / 0.8% |
| `post.near` | 9.9 / 9.9 / 538 / 0.2% | 106.5 / 106.5 / 5088 / 0.5% |
| `post.pair` | 37.2 / 37.2 / 538 / 0.8% | 382.7 / 382.6 / 5088 / 1.9% |
| `post.passage` | 26.2 / 26.2 / 538 / 0.5% | 278.2 / 278.2 / 5088 / 1.4% |
| `post.room` | 37.7 / 37.7 / 538 / 0.8% | 389.2 / 389.2 / 5088 / 2.0% |
| `post.span` | 19.6 / 19.6 / 538 / 0.4% | 208.1 / 208.0 / 5088 / 1.1% |
| `sign.anchor` | 20.1 / 20.1 / 538 / 0.4% | 201.1 / 200.3 / 5088 / 1.0% |
| `sign.clutter` | 34.1 / 34.1 / 538 / 0.7% | 408.6 / 408.2 / 5088 / 2.1% |
| `sign.faces` | 12.4 / 12.4 / 538 / 0.3% | 144.1 / 144.1 / 5088 / 0.7% |
| `sign.footing` | 12.2 / 12.2 / 538 / 0.3% | 148.8 / 148.8 / 5088 / 0.8% |
| `sign.letter` | 17.8 / 17.8 / 538 / 0.4% | 217.0 / 216.9 / 5088 / 1.1% |
| `sign.mount` | 12.8 / 12.8 / 538 / 0.3% | 129.3 / 129.3 / 5088 / 0.7% |
| `sign.nearest` | 28.3 / 28.3 / 538 / 0.6% | 321.0 / 321.0 / 5088 / 1.6% |
| `sign.panel` | 12.3 / 12.3 / 538 / 0.3% | 131.0 / 131.0 / 5088 / 0.7% |
| `sign.projection` | 12.9 / 12.9 / 538 / 0.3% | 130.3 / 130.3 / 5088 / 0.7% |
| `sign.setback` | 12.2 / 12.2 / 538 / 0.3% | 128.0 / 128.0 / 5088 / 0.6% |
| `sign.visible` | 46.0 / 46.0 / 538 / 1.0% | 481.1 / 480.4 / 5088 / 2.4% |
| `slide.approach` | 2.0 / 2.0 / 538 / 0.0% | 23.5 / 23.5 / 5088 / 0.1% |
| `slide.gap` | 17.1 / 17.1 / 538 / 0.4% | 181.9 / 181.8 / 5088 / 0.9% |
| `slide.offset` | 3.0 / 3.0 / 538 / 0.1% | 32.7 / 32.7 / 5088 / 0.2% |
| `verge.area` | 7.4 / 7.4 / 538 / 0.2% | 71.7 / 71.7 / 5088 / 0.4% |
| `verge.bed` | 4.4 / 4.4 / 538 / 0.1% | 45.5 / 45.5 / 5088 / 0.2% |
| `verge.depth` | 4.1 / 4.1 / 538 / 0.1% | 42.0 / 42.0 / 5088 / 0.2% |
| `verge.drain` | 4.1 / 4.1 / 538 / 0.1% | 44.6 / 44.6 / 5088 / 0.2% |
| `verge.hedge` | 4.1 / 4.1 / 538 / 0.1% | 42.3 / 42.1 / 5088 / 0.2% |
| `assemble` | 2.1 / 2.1 / 538 / 0.0% | 25.0 / 25.0 / 5088 / 0.1% |
| `write` | 3.4 / 3.4 / 538 / 0.1% | 37.0 / 36.9 / 5088 / 0.2% |
| `total` | 4805.1 / 4787.3 / 538 / 100.0% | 19702.8 / 19882.4 / 5088 / 100.0% |

## Bound temporary JSON storage

With 2,048 rows per batch, peak MiB fell from 538 to 132 at 100k and
from 5,088 to 794 at 1M. Both reports matched with `cmp`. The first two
wall times (2.47 and 21.37 s) overlapped a Rust test build. The gain here
is space. The native command drops input text before judging. For large
mixed maps, put `units` before the tables. Rows needing recovery, an edit
header, a coverage window or a late unit declaration can force a retry
with the general reader and its original peak.

## Packed input

On the same rows with one worker the [packed reader](../docs/tables.md#packed-snapshots-for-the-native-judge)
cut loading excluding links from 10.12 s (batched JSON) to 1.29 s at
1M. The entire process took 10.31 s and peaked at 618 MiB. At 100k the
figures were 0.075 s loading, 1.21 s total and 79 MiB. Both outputs
matched the original JSON reports with `cmp`. These runs shared the
machine with a separate serial job. The input comes straight from the
generator. No JSON conversion is in the timed command.

```sh
n=1000000
python3 -m bench.full_size.packed target/full/$n.lox "$n"
python3 bench/full_size/run.py target/full/$n.lox target/full/pack$n target/release/lox-judge --packed
cmp target/full/base$n.report target/full/pack$n.report
```

The batched serial JSON references now also complete at 5M (95.50 s
wall, 94.89 CPU, 3,747 MiB) and 10M (218.75 s wall, 201.72 CPU,
7,435 MiB). They found exactly 30 and 60 faults and 150,000 and 300,000
gaps respectively. At 10M, loading excluding links took 110.30 s,
the indices 4.22 s, the rules 99.17 s and final assembly and writing
0.53 s. Other work on the machine included builds during these runs.
These are the first complete large reports, so use them as the comparison
for subsequent changes. There is no pre-change byte comparison at 5M or 10M.

Moving the stored map and spatial tree behind a shared reference, keeping
one projection cache and temporary lines per reader, took the serial packed
1M run from 10.31 to 11.51 s and 618 to 618 MiB. The report still matched.
This change alone brings no measured speedup.

## Whole rules on four workers

Add `--jobs 4` to the packed run above. At 1M, serial to parallel,
judging went from 8.83 to 2.12 s, total from 11.51 to 5.43 s and RSS
from 618 to 631 MiB. CPU time for the parallel rule phase was 7.78 s.
One sample per step, so the extra fraction beyond a fourfold gain is
within run variation. The workers share the same map and tree. Each
starts its own guests, keeps its own temporary lines and judges an
entire rule in order. The last slow rule can still leave other cores idle.

| Rows | Four workers, s | CPU s | Peak MiB | Rules elapsed s | CPU s in rules | Exact findings / gaps |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100,000 | 0.93 | 1.57 | 81 | 0.24 | 0.89 | 1 / 3,000 |
| 1,000,000 | 5.43 | 11.08 | 631 | 2.12 | 7.78 | 6 / 30,000 |
| 5,000,000 | 28.26 | 57.84 | 3,055 | 11.30 | 41.00 | 30 / 150,000 |
| 10,000,000 | 50.98 | 113.48 | 6,008 | 23.67 | 86.24 | 60 / 300,000 |

All four passed `cmp` against serial JSON. At 10M the packed load
without links took 19.28 s, links 0.40 s and the tree 2.68 s. The host
still sets up and checks the rules in sequence.

## Keeping the exact grid

Two signed five-byte coordinates save six bytes per vertex. The engine
still projects from the original integers and keeps Earth-centred doubles
for geometry. Peak RSS fell from 631 to 589 MiB at 1M and from 6,008 to
5,587 MiB at 10M. Reports matched the serial JSON runs. The corresponding
times, 7.78 and 84.27 s, overlapped other work on the machine. Use the
isolated runs below for timing.

## A slow rule by name

`--timings` includes guest steps (including engine words) and call count
on each named line. At 100k with four workers, `post.clear` used
2,572,348,000 steps for 36,000 calls. A full run took 0.77 s, or 0.79 s
with `--rule-steps 9999999999999` and an identical report. With
`--rule-steps post.clear=10000000` it stopped at call 140 in 0.52 ms
instead of 102 ms. Total was 0.71 s. These samples overlapped the replay
test. The only differences were the stopped entry, an open whole-rule
budget gap and exit 1. A test loops forever after two findings and
checks that neither survives. The cap is deterministic guest fuel, so
one expensive native operation can still hold a worker until it returns.

## Writing while judging

At 1M add `--record-passes` to the four-worker packed command, then run
again with `--spill target/full`. The 197 MiB JSON reports matched with
`cmp`. RSS fell from 1,532 to 544 MiB. Wall time rose from 8.63 to 13.27 s
and CPU from 17.62 to 22.69 s. Use disk when memory matters. A worker
writes provisional sorted batches every 4,096 first subjects. The final
merge reads at most 32 files together, always breaking ties in source
order. A rule that stops loses its files. Stdout gets only the assembled
report. A huge set of partners for one subject, schema findings, or
running out of scratch space can still break a run.

## Second night

These first measurements precede the smaller id, geometry and index
tables. See also the [final replay check](#rechecking-the-second-night).

Replace exactly one row in every hundred. Move a sign fault, bend a
path, shift a post and change readings, including depths and surveyed
heights. The ids, links, schema and rules stay fixed. The second full
map was generated independently of the edit and judged in a fresh
four-worker packed process. It passed the same exact-key check against
the second oracle. Then a single-threaded [experiment](full_size/nights.rs)
reconstructed the report from the first map and the small edit.

| Rows | First trace s | First jobs | Judged again | Edit and indices s | Second night s including edit | Fresh second s | Peak MiB, both nights in one process | Identical bytes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 100,000 | 1.68 | 932,000 | 13,019 | 0.05 | 0.125 | 0.69 | 146 | yes |
| 1,000,000 | 18.05 | 9,320,000 | 130,020 | 0.67 | 1.50 | 5.84 | 1,296 | yes |
| 5,000,000 | 85.23 | 46,600,000 | 650,032 | 4.05 | 8.73 | 30.16 | 6,250 | yes |
| 10,000,000 | 158.70 | 93,200,000 | 1,300,068 | 8.76 | 23.42 | 50.19 | 12,396 | yes |

The trace column times judging with dependency capture on an open map.
Replay includes reading the edit, applying it, rebuilding indices,
scanning the trace, judging selected jobs and making the pretty report
in memory. It excludes comparison with the saved file. Peak includes a
separate rule's settings cache and the comparison. Builds or another
run overlapped some samples. A fast replay costs more memory and a
slower first night.

* A job is one rule on a first subject with all its link occurrences.
  Keep a sequence of read ids and its nonempty answer. Use the engine's
  `judge_reads` and `judge_near` as in Live. Include the owner itself,
  changed ids from the edit, readers of those ids and readers of nearby
  origins within the rule's reach. Previously empty searches matter too.
  Prior reads cover departures. Search the new map for arrivals.
* At 10M, `path.network` redid 14,284 of 1M jobs, `post.clear` 42,868
  of 3.6M, and `chute.crossings` 57,130 of 400k. Reassemble retained
  replies in original order before the usual sort. The test uses a
  flat list of numbers instead of Live's Python dictionaries and sets.
* The original settings cache was different. On 10M, `sign.mount`
  used 3M guest calls (12.32 s), then zero on unchanged data (3.28 s),
  then all 3M after the edit (17.48 s). These times are for the engine
  cache. The actual [watch evaluator](full_size/watch_cache.py) on
  100k and 1M also made all, zero, then all calls. At 1M it took 20.74,
  0.29 and 13.20 s and peaked at 5,700 MiB. It reopened changed JSON
  through the general editor. I did not run that Python path at 5M
  or 10M given the loading peak above.
* These four experiments did not cover insertions,
  removals, changed links, coverage, profiles, stops, edits to the
  rules themselves or restoring a cache after process exit. Replaying
  saved jobs skips their fuel use. A general implementation must account
  for that work, reproduce profile notes and retire stale jobs.
  Repeated in-place edits also leave old vertex storage behind.

The [current watch benchmark](instant.md) includes a second check on this
map. The final command below now counts the calls affected by the edit
and compares the complete answer with a fresh serial judgement.

Reproduce after building the country and first snapshot. Choose one
size at a time. Run the last two lines only at 100k and 1M here.

```sh
n=1000000
python3 bench/full_size/park.py target/full/edit$n.json "$n" --edit
python3 -m bench.full_size.packed target/full/second$n.lox "$n" --second
python3 bench/full_size/run.py target/full/second$n.lox target/full/night$n target/release/lox-judge --packed --jobs 4
ROWS=$n cargo test --locked --release -p loxodrome-host --lib nights::second_night -- --ignored --nocapture
python3 bench/full_size/park.py target/full/second$n.json "$n" --second
.venv/bin/python bench/full_size/watch_cache.py "$n"
```

## Holding ids together

The original id dictionary kept a reference-counted allocation per name
and stored a reference in both a list and a hash table. The new one
keeps the UTF-8 together, with end offsets and an append-only index.
Lookups compare the full string even on a hash match.

With four workers and disk batches at 1M, peak fell from 543 to 476 MiB
and CPU from 12.86 to 11.63 s. Wall was 5.72 before and 6.23 s after,
with the latter sharing the machine with a build. At 100k, 73 to 69 MiB.
Both reports matched. At 100k I also put `sign.mount` and `sign.letter`
on trial and compared the baseline JSON command to `--jobs auto` with
spill, recorded passes and a high step cap. Same bytes and exit 0.

At 20M the new layout took 137.35 s wall and 212.60 s CPU, 8.70 GiB
peak, with 120 planted findings and 600,000 expected gaps. This probe
overlapped builds and generating another map. The extra districts form
a new strip to the east. It is a capacity check, outside the main sweep.

At 25M the same command took 185.65 s wall and 291.80 s CPU with
10.63 GiB peak. It found exactly 150 faults and 750,000 gaps.
At 30M the load including links completed at 10.76 GiB. The process
crossed the 12 GiB guard while building the tree at 88.17 s before
any rule. For the 30M probes the packed file was stored compressed to
save disk and decompressed through a pipe. Wall includes waiting for
the pipe, CPU is the judge's alone. Other work included builds.

## Smaller geometry tables

A table has a single geometry property. Store one zero length for all
its points, lengths by row for lines and areas, and offsets into heights
only on surveyed tables. The chord calculation stays the same. At 1M,
476 to 457 MiB, 6.23 to 4.98 s wall and 11.63 to 10.62 s CPU. At
10M, 4,265 MiB and 55.78 s. Reports matched the serial references.
These samples overlapped builds. A test removes a surveyed row, replaces
another and restores both, checking their lengths and heights.

## A smaller spatial index

A point has identical lower and upper coordinates. Keep one corner for
it, a separate upper corner only for boxes that need one, and a
bounding box only at interior nodes. Leaves test each item's full
double-precision box. The split, comparison and distance calculations
stay the same. An exhaustive search checks candidate sets across splits.

At 1M, RSS went from 457 to 434 MiB. Indexing the spatial boxes took
0.34 instead of 0.23 s. Process wall was 4.64 instead of 4.98 s,
CPU 10.93 instead of 10.62 s. The benefit is capacity. Both the 100k
and 1M reports matched the original bytes. At 30M, geometry storage
took RSS at the end of loading from 10.76 to 10.17 GiB. With the
smaller tree the process completed indexing at 11.42 GiB.

The 30M retry completed in 189.50 s wall and 326.12 s CPU at 11.65
GiB peak. All 180 planted faults were found, with exactly 900,000
missing-letter gaps. As with 20M and 25M this comparison is against
the generated oracle. No baseline could load these maps. There is no
claim of a pre-change byte comparison at these sizes.

**The next stop was at 35M.** Loading and connecting completed at
11.74 GiB. During spatial indexing RSS crossed 12 GiB after 85.43 s
(64.94 CPU), with no judgement. The same 12 GiB process guard thus
moved from somewhere between 1M and 5M to between 30M and 35M.
This bracket applies to this invented distribution. The OS never had
to kill a process.

To repeat a pressure probe use the packed command with `n=20000000`,
`25000000`, `30000000` or `35000000`, four workers and disk batches.
Keep the guard in the harness. I fed the last probe from the same
compressed 30M data with five million more generated rows, inserting
the extra frames at the end of each table. A fresh export of 35M has
the same rows in order and can differ at frame boundaries. Direct
file times will differ from pipe times.

## Final sweep

Each row is a fresh process on the same four-CPU machine with no other
benchmark or build running. The OS file cache was left alone. Release
with LTO off, seed 42. The clock starts with compiled modules and an
existing typed snapshot on local disk.
As above, seconds, CPU summed over threads, index includes reverse links
and the spatial tree. Report includes assembly and writing to stdout.
Writing provisional batches is charged to the rules.

| Rows | Load | Index | 60 rules | Report | Wall | CPU | Peak MiB | Findings / gaps |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 100,000 | 0.081 | 0.030 | 0.225 | 0.007 | 0.685 | 1.266 | 65 | 1 / 3,000 |
| 1,000,000 | 2.307 | 0.335 | 3.181 | 0.091 | 6.265 | 14.933 | 431 | 6 / 30,000 |
| 5,000,000 | 8.265 | 2.321 | 13.048 | 0.459 | 24.533 | 57.805 | 2,059 | 30 / 150,000 |
| 10,000,000 | 17.830 | 5.440 | 21.883 | 0.905 | 46.624 | 104.757 | 3,998 | 60 / 300,000 |

The original reader with clocks took 3.81 s and 31.29 s on the two
smaller maps in a fresh recheck before this sweep. All successful
reports passed the oracle. `cmp` matched the original bytes at 100k
and 1M, and the first complete serial JSON reports at 5M and 10M.
Three 10k maps with seeds 0, 137 and 8192 matched in JSON and packed
form. JSON recovery from a bad quantity, a missing link target and an
invalid outline matched the original including recorded passes. The
reader refused a truncated packed file.

At 10M, loading took 38.2%, indexing 11.7%, judging 46.9% and
finishing the report 1.9%. The rest includes setup and teardown.
The slowest rule was `post.clear`, 6.72 s on 3,600,000 calls.
Packed decoding and populating the columns are serial here. The frames
are below the threshold for parallel projection. The host builds the
reverse links and tree once. Indexing, final merging and JSON output use
one core each in turn.

**Eight cores are an estimate.** Hold the time outside judging fixed
and give the 80.21 CPU seconds in the rule phase perfect balance on
eight cores, allowing at least the longest rule's elapsed time. That
gives about 35 s total. Contention, the order of the last few rules,
extra guest instances and the storage device can change this. The
30-minute and 32 GiB goal was already met on four CPUs with 16 GiB.
I did not run on eight cores or measure a series of overnight runs.

After building the rules and serial references as above, repeat on Linux
from the checkout. Use distinct names for saved reference reports.

```bash
for n in 100000 1000000 5000000 10000000; do
  python3 -m bench.full_size.packed target/full/$n.lox "$n"
  python3 bench/full_size/run.py target/full/$n.lox target/full/after$n \
    target/release/lox-judge --packed --jobs 4 --spill target/full
  cmp target/full/base$n.report target/full/after$n.report
done
python3 bench/full_size/table.py target/full/after{100000,1000000,5000000,10000000}.jsonl
```

Here `base` means the serial JSON report saved by the commands in
[Repeat](#repeat). Use the current binary for a complete serial reference.
To reproduce the original failure, build the host at `fb41bcf` separately
and preserve its two completed reports.

### One worker and a late stop at 10M

For a direct comparison, change only `--jobs` on the final 10M command.
Both reports were byte-identical.

| Workers | Judging s | Wall s | CPU s | Peak MiB |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 81.22 | 99.16 | 98.98 | 3,937 |
| 4 | 21.88 | 46.62 | 104.76 | 3,998 |

Four workers sped up judging by 3.71× and the whole process by 2.13×.
The extra workers shared the map. Loading still used one core.

With four workers I also added `--rule-steps sign.letter=7500000000`.
The rule stopped after 1,475,188 of 3,000,000 calls, past 360 complete
batches. It took 0.98 s against 1.82 s normally. The process finished
in 42.77 s with exit 1. The benchmark checker expects exit 4 for an
uncapped run, so I checked the stopped report separately. One whole-rule
`budget` gap replaced all the letter gaps and one stop named the rule.
Every other field matched the full run, including all 60 findings. No
scratch files remained.

### Rechecking the second night

I repeated the one-percent edits with the final code. Each new full
run used a fresh process, the same options as the final sweep and
`--rule-steps 1000000000000`. This leaves room for all sixty rules.
The full runs were isolated. Each passed the second oracle and matched
the earlier second-night report byte for byte. Each replay independently
matched that same file, including the trailing newline.

| Rows | Full wall s | Full CPU s | Full peak MiB | Jobs refreshed | Replay s including edit | Peak MiB for both nights with trace and watch cache |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100,000 | 0.704 | 1.298 | 65 | 13,019 | 0.167 | 136 |
| 1,000,000 | 5.002 | 11.187 | 433 | 130,020 | 2.455 | 1,168 |
| 5,000,000 | 20.608 | 51.466 | 2,065 | 650,032 | 7.284 | 5,592 |
| 10,000,000 | 46.858 | 104.583 | 4,006 | 1,300,068 | 14.663 | 11,206 |

At 10M this kept 98.61% of first-subject jobs. The replay measurements
include some overlap with tests and use a map already in memory. Use
them to assess the cost of keeping dependencies and the work avoided.
Only the full run is available as a nightly command.

### Final timings by rule

Wall ms / CPU ms / process peak MiB to date / share of process wall time.
Rule clocks overlap. Use `rules` for elapsed judging time. Links are
included in `load_including_links`. RSS includes every worker.

| Stage or rule | after100000 | after1000000 | after5000000 | after10000000 |
| --- | ---: | ---: | ---: | ---: |
| `setup` | 318.4 / 317.9 / 20 / 46.5% | 305.6 / 305.5 / 20 / 4.9% | 305.8 / 305.7 / 20 / 1.2% | 344.2 / 344.2 / 20 / 0.7% |
| `load_including_links` | 84.9 / 81.8 / 60 / 12.4% | 2353.6 / 2332.9 / 373 / 37.6% | 8533.3 / 8479.2 / 1763 / 34.8% | 18485.8 / 18315.3 / 3470 / 39.6% |
| `links` | 4.1 / 4.1 / 60 / 0.6% | 47.0 / 47.0 / 373 / 0.7% | 268.1 / 268.1 / 1763 / 1.1% | 656.2 / 656.2 / 3470 / 1.4% |
| `tree` | 25.7 / 25.7 / 62 / 3.7% | 288.1 / 288.1 / 423 / 4.6% | 2052.9 / 2048.0 / 2029 / 8.4% | 4783.3 / 4766.1 / 3940 / 10.3% |
| `validation` | 0.1 / 0.1 / 62 / 0.0% | 0.1 / 0.1 / 423 / 0.0% | 0.9 / 0.9 / 2029 / 0.0% | 4.3 / 4.3 / 3940 / 0.0% |
| `rules` | 224.7 / 825.8 / 65 / 32.8% | 3181.0 / 11887.2 / 431 / 50.8% | 13048.0 / 46391.9 / 2059 / 53.2% | 21882.6 / 80211.8 / 3998 / 46.9% |
| `chute.band` | 22.5 / 22.5 / 64 / 3.3% | 210.4 / 210.1 / 425 / 3.4% | 1387.9 / 1375.0 / 2034 / 5.7% | 2205.4 / 2203.4 / 3948 / 4.7% |
| `chute.crossings` | 12.3 / 12.3 / 64 / 1.8% | 134.1 / 134.1 / 425 / 2.1% | 600.9 / 600.9 / 2034 / 2.4% | 1258.7 / 1252.2 / 3948 / 2.7% |
| `chute.enters` | 19.7 / 19.4 / 64 / 2.9% | 183.4 / 183.4 / 425 / 2.9% | 1229.5 / 1213.4 / 2034 / 5.0% | 1989.5 / 1976.5 / 3948 / 4.3% |
| `chute.landing` | 3.5 / 3.5 / 64 / 0.5% | 34.4 / 34.2 / 425 / 0.5% | 184.3 / 183.0 / 2034 / 0.8% | 407.5 / 403.4 / 3948 / 0.9% |
| `chute.shade` | 4.6 / 4.6 / 64 / 0.7% | 81.9 / 81.2 / 425 / 1.3% | 219.6 / 217.9 / 2034 / 0.9% | 488.7 / 488.7 / 3948 / 1.0% |
| `chute.steep` | 24.9 / 24.9 / 64 / 3.6% | 293.8 / 290.0 / 426 / 4.7% | 1569.1 / 1529.3 / 2037 / 6.4% | 2616.9 / 2570.4 / 3955 / 5.6% |
| `chute.surveys` | 5.1 / 5.1 / 64 / 0.7% | 59.0 / 59.0 / 425 / 0.9% | 720.0 / 668.2 / 2034 / 2.9% | 593.8 / 589.6 / 3948 / 1.3% |
| `chute.turns` | 6.2 / 6.2 / 64 / 0.9% | 83.3 / 83.3 / 426 / 1.3% | 349.9 / 343.6 / 2035 / 1.4% | 638.1 / 636.0 / 3950 / 1.4% |
| `frame.length` | 2.1 / 2.1 / 64 / 0.3% | 19.3 / 19.3 / 425 / 0.3% | 102.1 / 101.4 / 2034 / 0.4% | 184.6 / 182.4 / 3948 / 0.4% |
| `frame.posts` | 1.8 / 1.8 / 64 / 0.3% | 18.0 / 18.0 / 425 / 0.3% | 91.2 / 91.2 / 2034 / 0.4% | 183.5 / 183.4 / 3948 / 0.4% |
| `frame.sheet` | 2.3 / 2.3 / 64 / 0.3% | 29.0 / 29.1 / 425 / 0.5% | 104.3 / 103.4 / 2034 / 0.4% | 198.3 / 198.2 / 3948 / 0.4% |
| `net.tested` | 2.9 / 2.9 / 64 / 0.4% | 25.9 / 25.9 / 426 / 0.4% | 130.1 / 130.1 / 2036 / 0.5% | 262.9 / 255.9 / 3953 / 0.6% |
| `path.arrivals` | 5.5 / 5.5 / 64 / 0.8% | 85.3 / 85.3 / 426 / 1.4% | 253.8 / 252.4 / 2037 / 1.0% | 529.5 / 510.6 / 3955 / 1.1% |
| `path.branches` | 4.9 / 4.9 / 64 / 0.7% | 74.3 / 74.2 / 426 / 1.2% | 235.2 / 234.8 / 2037 / 1.0% | 480.7 / 453.9 / 3955 / 1.0% |
| `path.camber` | 4.2 / 4.2 / 64 / 0.6% | 73.4 / 73.4 / 426 / 1.2% | 202.6 / 202.6 / 2037 / 0.8% | 428.1 / 415.4 / 3955 / 0.9% |
| `path.change` | 6.5 / 6.5 / 64 / 0.9% | 81.0 / 81.0 / 426 / 1.3% | 304.0 / 302.2 / 2038 / 1.2% | 678.7 / 678.7 / 3957 / 1.5% |
| `path.chord` | 8.3 / 8.2 / 64 / 1.2% | 86.6 / 86.5 / 426 / 1.4% | 380.7 / 380.3 / 2038 / 1.6% | 778.9 / 776.8 / 3957 / 1.7% |
| `path.crest` | 6.1 / 6.1 / 64 / 0.9% | 75.8 / 75.8 / 426 / 1.2% | 316.4 / 316.3 / 2038 / 1.3% | 623.5 / 623.2 / 3957 / 1.3% |
| `path.detour` | 7.5 / 7.5 / 64 / 1.1% | 86.5 / 85.9 / 426 / 1.4% | 422.6 / 419.1 / 2038 / 1.7% | 858.3 / 852.2 / 3957 / 1.8% |
| `path.grade` | 4.2 / 4.2 / 64 / 0.6% | 40.7 / 40.6 / 426 / 0.7% | 203.4 / 202.1 / 2038 / 0.8% | 404.4 / 404.4 / 3957 / 0.9% |
| `path.headroom` | 4.3 / 4.3 / 64 / 0.6% | 40.9 / 40.9 / 426 / 0.7% | 215.5 / 213.4 / 2038 / 0.9% | 422.6 / 422.4 / 3957 / 0.9% |
| `path.join` | 8.1 / 8.1 / 64 / 1.2% | 90.5 / 90.3 / 426 / 1.4% | 452.2 / 452.2 / 2038 / 1.8% | 900.3 / 898.2 / 3957 / 1.9% |
| `path.lip` | 4.1 / 4.1 / 64 / 0.6% | 41.0 / 41.0 / 426 / 0.7% | 206.0 / 204.7 / 2038 / 0.8% | 400.1 / 399.8 / 3957 / 0.9% |
| `path.network` | 9.5 / 9.5 / 64 / 1.4% | 92.2 / 92.2 / 426 / 1.5% | 485.4 / 485.3 / 2038 / 2.0% | 916.9 / 916.3 / 3958 / 2.0% |
| `path.step` | 4.6 / 4.5 / 64 / 0.7% | 40.9 / 40.9 / 426 / 0.7% | 210.0 / 209.8 / 2038 / 0.9% | 415.8 / 415.8 / 3958 / 0.9% |
| `path.stretch` | 5.2 / 5.2 / 64 / 0.8% | 52.6 / 52.3 / 426 / 0.8% | 259.1 / 257.5 / 2038 / 1.1% | 507.3 / 505.2 / 3958 / 1.1% |
| `path.waymarks` | 6.2 / 6.2 / 64 / 0.9% | 59.0 / 58.9 / 426 / 0.9% | 302.0 / 301.8 / 2043 / 1.2% | 617.7 / 617.6 / 3967 / 1.3% |
| `path.width` | 4.4 / 4.4 / 64 / 0.6% | 40.9 / 40.9 / 427 / 0.7% | 237.8 / 237.8 / 2038 / 1.0% | 421.4 / 419.4 / 3958 / 0.9% |
| `pit.sand` | 1.7 / 1.7 / 64 / 0.2% | 16.9 / 16.7 / 426 / 0.3% | 85.5 / 85.0 / 2038 / 0.3% | 165.1 / 165.1 / 3958 / 0.4% |
| `pit.sides` | 3.3 / 3.3 / 65 / 0.5% | 32.6 / 32.6 / 428 / 0.5% | 221.4 / 221.4 / 2053 / 0.9% | 322.4 / 322.3 / 3977 / 0.7% |
| `pit.size` | 2.7 / 2.7 / 65 / 0.4% | 27.0 / 27.0 / 430 / 0.4% | 155.5 / 154.2 / 2048 / 0.6% | 278.6 / 278.6 / 3987 / 0.6% |
| `post.apron` | 40.7 / 40.5 / 65 / 5.9% | 447.2 / 444.2 / 431 / 7.1% | 2509.2 / 2462.5 / 2059 / 10.2% | 4559.7 / 4541.4 / 3997 / 9.8% |
| `post.capacity` | 15.8 / 15.7 / 65 / 2.3% | 169.7 / 169.7 / 431 / 2.7% | 978.7 / 962.8 / 2058 / 4.0% | 1721.6 / 1717.4 / 3997 / 3.7% |
| `post.clear` | 63.5 / 63.5 / 65 / 9.3% | 897.1 / 875.6 / 431 / 14.3% | 3952.7 / 3896.8 / 2059 / 16.1% | 6722.5 / 6707.0 / 3997 / 14.4% |
| `post.depth` | 17.6 / 17.6 / 65 / 2.6% | 180.8 / 179.7 / 431 / 2.9% | 1174.6 / 1128.5 / 2058 / 4.8% | 1811.2 / 1807.1 / 3997 / 3.9% |
| `post.load` | 15.9 / 15.9 / 65 / 2.3% | 167.2 / 167.2 / 431 / 2.7% | 849.1 / 847.1 / 2058 / 3.5% | 1636.1 / 1633.9 / 3997 / 3.5% |
| `post.near` | 9.7 / 9.7 / 65 / 1.4% | 102.4 / 102.3 / 431 / 1.6% | 567.8 / 561.5 / 2059 / 2.3% | 1021.9 / 1017.8 / 3997 / 2.2% |
| `post.pair` | 37.8 / 37.8 / 65 / 5.5% | 589.2 / 585.7 / 431 / 9.4% | 2261.5 / 2242.1 / 2059 / 9.2% | 4407.8 / 4388.9 / 3997 / 9.5% |
| `post.passage` | 26.8 / 26.8 / 65 / 3.9% | 288.4 / 288.4 / 431 / 4.6% | 1670.1 / 1619.6 / 2059 / 6.8% | 2805.8 / 2798.6 / 3997 / 6.0% |
| `post.room` | 41.7 / 41.4 / 65 / 6.1% | 1256.6 / 1184.0 / 431 / 20.1% | 2424.2 / 2395.8 / 2059 / 9.9% | 4595.6 / 4555.1 / 3997 / 9.9% |
| `post.span` | 19.5 / 19.5 / 65 / 2.8% | 751.7 / 723.1 / 431 / 12.0% | 977.8 / 977.2 / 2059 / 4.0% | 2034.5 / 2023.9 / 3997 / 4.4% |
| `sign.anchor` | 20.6 / 20.6 / 65 / 3.0% | 744.8 / 699.5 / 431 / 11.9% | 1467.4 / 1454.5 / 2059 / 6.0% | 2023.7 / 2022.9 / 3997 / 4.3% |
| `sign.clutter` | 34.6 / 34.6 / 65 / 5.0% | 1184.7 / 1077.3 / 431 / 18.9% | 2274.3 / 2253.4 / 2059 / 9.3% | 4115.4 / 4089.8 / 3998 / 8.8% |
| `sign.faces` | 12.4 / 12.4 / 65 / 1.8% | 236.7 / 232.6 / 431 / 3.8% | 741.2 / 702.1 / 2059 / 3.0% | 1249.9 / 1235.3 / 3998 / 2.7% |
| `sign.footing` | 12.3 / 12.3 / 65 / 1.8% | 274.9 / 260.1 / 431 / 4.4% | 822.2 / 804.7 / 2059 / 3.4% | 1216.5 / 1201.4 / 3998 / 2.6% |
| `sign.letter` | 17.4 / 17.4 / 65 / 2.5% | 346.4 / 337.2 / 431 / 5.5% | 901.8 / 892.4 / 2059 / 3.7% | 1822.4 / 1789.1 / 3998 / 3.9% |
| `sign.mount` | 13.0 / 13.0 / 65 / 1.9% | 227.6 / 223.4 / 431 / 3.6% | 700.7 / 700.3 / 2059 / 2.9% | 1217.4 / 1215.1 / 3998 / 2.6% |
| `sign.nearest` | 30.6 / 30.4 / 65 / 4.5% | 427.1 / 422.0 / 431 / 6.8% | 1900.6 / 1886.0 / 2059 / 7.7% | 3106.0 / 3102.5 / 3998 / 6.7% |
| `sign.panel` | 12.0 / 12.0 / 65 / 1.8% | 150.0 / 150.0 / 431 / 2.4% | 920.6 / 909.0 / 2059 / 3.8% | 1226.8 / 1226.6 / 3998 / 2.6% |
| `sign.projection` | 13.7 / 13.7 / 65 / 2.0% | 134.9 / 134.6 / 431 / 2.2% | 912.8 / 912.7 / 2059 / 3.7% | 1423.4 / 1410.6 / 3998 / 3.1% |
| `sign.setback` | 12.2 / 12.2 / 65 / 1.8% | 125.2 / 125.1 / 431 / 2.0% | 883.1 / 883.1 / 2059 / 3.6% | 1288.2 / 1280.0 / 3998 / 2.8% |
| `sign.visible` | 46.5 / 46.5 / 65 / 6.8% | 491.5 / 489.2 / 431 / 7.8% | 3014.0 / 2985.4 / 2059 / 12.3% | 4702.6 / 4685.9 / 3998 / 10.1% |
| `slide.approach` | 1.9 / 1.9 / 65 / 0.3% | 27.7 / 25.7 / 431 / 0.4% | 104.4 / 104.4 / 2059 / 0.4% | 177.1 / 177.1 / 3998 / 0.4% |
| `slide.gap` | 18.1 / 18.1 / 65 / 2.6% | 203.3 / 203.0 / 431 / 3.2% | 1219.7 / 1199.2 / 2059 / 5.0% | 1730.4 / 1726.3 / 3998 / 3.7% |
| `slide.offset` | 3.0 / 3.0 / 65 / 0.4% | 31.6 / 31.6 / 431 / 0.5% | 410.3 / 386.7 / 2059 / 1.7% | 341.5 / 341.5 / 3998 / 0.7% |
| `verge.area` | 7.8 / 7.7 / 65 / 1.1% | 77.6 / 77.6 / 431 / 1.2% | 415.9 / 411.8 / 2059 / 1.7% | 753.5 / 753.4 / 3998 / 1.6% |
| `verge.bed` | 5.0 / 5.0 / 65 / 0.7% | 59.4 / 59.4 / 431 / 0.9% | 236.8 / 236.8 / 2059 / 1.0% | 439.2 / 437.1 / 3998 / 0.9% |
| `verge.depth` | 4.2 / 4.2 / 65 / 0.6% | 80.4 / 78.4 / 431 / 1.3% | 302.8 / 302.8 / 2059 / 1.2% | 410.2 / 408.0 / 3998 / 0.9% |
| `verge.drain` | 4.2 / 4.2 / 65 / 0.6% | 50.5 / 50.5 / 431 / 0.8% | 305.5 / 303.5 / 2059 / 1.2% | 415.7 / 415.4 / 3998 / 0.9% |
| `verge.hedge` | 4.4 / 4.3 / 65 / 0.6% | 51.0 / 50.9 / 431 / 0.8% | 202.1 / 202.1 / 2059 / 0.8% | 414.5 / 414.2 / 3998 / 0.9% |
| `assemble` | 0.2 / 0.2 / 65 / 0.0% | 0.2 / 0.2 / 431 / 0.0% | 1.0 / 1.0 / 2059 / 0.0% | 0.2 / 0.2 / 3998 / 0.0% |
| `write` | 6.3 / 6.3 / 65 / 0.9% | 91.1 / 91.0 / 431 / 1.5% | 458.0 / 457.1 / 2059 / 1.9% | 904.9 / 904.2 / 3998 / 1.9% |
| `total` | 685.0 / 1266.3 / 65 / 100.0% | 6265.3 / 14933.2 / 431 / 100.0% | 24533.3 / 57805.2 / 2059 / 100.0% | 46624.4 / 104757.1 / 3998 / 100.0% |
