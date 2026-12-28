# One country on one machine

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

From the root, on Linux with the checkout toolchain, run the following.
The run command inside the loop produces a report and a log when the
map fits. Building modules and generating input are outside the clock.

```sh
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
* The settings cache behind watch is different. On 10M, `sign.mount`
  used 3M guest calls (12.32 s), then zero on unchanged data (3.28 s),
  then all 3M after the edit (17.48 s). These times are for the engine
  cache. The actual [watch evaluator](full_size/watch_cache.py) on
  100k and 1M also made all, zero, then all calls. At 1M it took 20.74,
  0.29 and 13.20 s and peaked at 5,700 MiB. It reopens changed JSON
  through the general editor. I did not run that Python path at 5M
  or 10M given the loading peak above.
* No incremental command. These four matches do not cover insertions,
  removals, changed links, coverage, profiles, stops, edits to the
  rules themselves or restoring a cache after process exit. Replaying
  saved jobs skips their fuel use. A general implementation must account
  for that work, reproduce profile notes and retire stale jobs.
  Repeated in-place edits also leave old vertex storage behind.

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
This is a bracket on this invented distribution, not a universal row
limit or a measurement of the OS killing a process.

To repeat a pressure probe use the packed command with `n=20000000`,
`25000000`, `30000000` or `35000000`, four workers and disk batches.
Keep the guard in the harness. I fed the last probe from the same
compressed 30M data with five million more generated rows, inserting
the extra frames at the end of each table. A fresh export of 35M has
the same rows in order and can differ at frame boundaries. Direct
file times will differ from pipe times.
