# From a saved rule to a verdict

See [the Rust compiler trace](rust-save.md) for the cost of a changed Rust body.

The command here is `lox watch`, running the park's **post.clear** in
[Python](../tests/park/rules/post_clear.py), [TypeScript](../tests/park/rules/post_clear.ts)
and [Rust](../tests/park/rules/post_clear.rs).
The original watcher already kept the map on a source save. Its Python path
builds with line information, runs the examples and judges the map. It skips
the formatter and external type checker used by some other commands.
Timings of a separate `make try` include different work.

## Repeat on Linux

Use a trusted checkout. The [driver](instant.py) copies the park to a new temporary
directory, keeping all the other rules in its Rust crate. It runs the installed CLI
from the same virtual environment as the driver. Build the shared park measurements
first. The following commands take the instrumented measurements on the **baseline**
(`e55fac8` with the two benchmark scripts copied in).

```sh
export CARGO_PROFILE_RELEASE_LTO=false CARGO_BUILD_JOBS=4
uv sync --locked
npm ci --no-audit --no-fund
make measures
.venv/bin/python bench/instant.py --phases > target/save-phases.jsonl
.venv/bin/python bench/instant.py --table < target/save-phases.jsonl
```

Linux 6.18.64 x86-64, EPYC 9V74, four CPUs by quota, 16 GiB,
Python 3.12.14, Node 24.22.3, Rust nightly-2026-12-26. LTO off for the
native extension. The Rust rule keeps its usual optimized profile.
Clocks run from renaming the new file into place to receiving the newline
at the end of the JSON answer on a pipe. Cold starts run from launching
the process through the first answer, with packages already installed and
OS caches left alone. Creating the input is outside both clocks.

* At each of 16 or 50,000 sites there is a post and a slide. The posts are on
  a grid near the equator with 100,000 nanodegrees between sites, except
  P1 is 2,696 nanodegrees east of P0. The slide table contains links and
  the net table is empty.
* Every source save changes the actual 300 mm search to a new literal just
  above or below the 300.12 mm distance. P0 and P1 enter and leave the
  findings together. All examples must pass. On the large park this alternates
  between 5,001 and 4,999 findings. Replaying one or two cached modules would
  measure a different operation.
* The large map then gets whole JSON replacements, moving the same 1,000
  slides across the limit each turn. Exactly 1% of all rows change. This
  includes noticing, reading, loading, updating links, spatial indexing,
  judging, calculating differences and writing the complete reply.
* Memory is a sampled peak for each answer, summing resident pages for
  the watcher and descendants every 10 ms via Linux `/proc`. It counts
  shared pages in each process and can miss shorter peaks. It excludes the
  driver, which generates maps and consumes the answers.

## Live results

The comparison below uses the same machine and clock as the phase table.
Run the current driver on the branch and on `d33cd87` with just
`bench/instant.py` copied across. Use a separate installed build for each
revision. These runs have no phase probes. Each side gets a new checkout
of the invented park for each process. Finish other builds first.

```sh
.venv/bin/python bench/instant.py --languages py --turns 0 --edits 0 --repeat 20 > target/saves.jsonl
.venv/bin/python bench/instant.py --languages py --turns 21 --edits 21 >> target/saves.jsonl
.venv/bin/python bench/instant.py --languages ts --turns 0 --edits 0 --repeat 6 >> target/saves.jsonl
.venv/bin/python bench/instant.py --languages ts,rs --turns 7 --edits 7 >> target/saves.jsonl
.venv/bin/python bench/instant.py --table < target/saves.jsonl
.venv/bin/python bench/instant.py --languages py --turns 101 --edits 51 --no-rss > target/pipe.jsonl
.venv/bin/python bench/instant.py --table < target/pipe.jsonl
```

For cold repetitions I alternated revisions, using separate launches
instead of `--repeat`. Each run of successive edits contributes its first
cold observation too. The two Rust cold starts per revision are single
observations, one per size. The private Cargo target starts empty each time.

### What appears at the terminal

Run `.venv/bin/python bench/instant_terminal.py > target/terminal.jsonl`
and `.venv/bin/python bench/instant.py --table < target/terminal.jsonl` on
each revision. Copy [the terminal driver](instant_terminal.py) alongside
`instant.py` on the baseline. This runs the Python rule with plain
`lox watch`. The first three one-shot runs establish the exact initial
message and the two possible changes. Each of 101 new radii must then
produce the expected two lines for P0 and P1. The clock stops on the
last byte. It excludes memory sampling and screen rendering.

| Rows | Saves each | Before ms, median / p95 | Watch ms, median / p95 |
| ---: | ---: | ---: | ---: |
| 32 | 101 | 239.7 / 357.4 | 82.1 / 130.2 |
| 100,000 | 101 | 579.4 / 911.9 | 260.1 / 397.1 |

The small park beat 300 ms at p95. Only 82 of 101 saves finished in
under 100 ms. On the large park 82 of 101 finished in under 300 ms.
All 202 terminal replies matched the baseline. The runs below request
the full JSON report. Timings varied between series, particularly at p95.

### Python JSON saves without a memory sampler

The parent reads one complete JSON line from the pipe. This longer run
leaves out the extra thread walking `/proc` for memory every 10 ms.
It keeps every turn, including the first edit and periodic full map reloads.
Values are milliseconds, **median / p95** by nearest rank.

| Edit | Saves each | Before | Watch |
| --- | ---: | ---: | ---: |
| Rule on 32 rows | 101 | 251.8 / 540.4 | 81.0 / 174.5 |
| Rule on 100,000 rows | 101 | 563.5 / 756.8 | 247.8 / 309.9 |
| 1% of 100,000 rows | 51 | 760.4 / 961.6 | 311.2 / 436.0 |

The 32-row p95 beat 300 ms. Of 101 saves, 91 finished in under 100 ms.
The 100,000-row p95 missed 300 ms by 10 ms. Moving 1% of the rows was
2.44× as fast at the median and 2.21× at p95. On 50 edits the host made
1,000 calls. It made all 50,000 on one periodic reload. The verdict bytes
for all 255 answers matched the corresponding baseline runs.

### Timings with memory sampling

Each memory column is the **median / p95** of the peak summed RSS per
answer, in MiB. Times are again **median / p95** in ms. The shorter
series is a separate measurement. Its p95 can be quite different.

| New rule body | Saves each | Before | Watch | Before MiB | Watch MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python 32 | 21 | 274.4 / 632.4 | 82.4 / 117.6 | 54.6 / 55.0 | 50.7 / 70.3 |
| Python 100,000 | 21 | 654.2 / 1,056.0 | 269.3 / 509.3 | 223.5 / 225.1 | 277.3 / 295.2 |
| TypeScript 32 | 7 | 496.6 / 952.3 | 305.5 / 534.6 | 179.0 / 184.2 | 192.1 / 201.5 |
| TypeScript 100,000 | 7 | 1,003.6 / 1,304.5 | 531.0 / 679.7 | 345.2 / 354.4 | 412.0 / 423.5 |
| Rust 32 | 7 | 10,495.3 / 11,744.7 | 10,003.4 / 11,060.0 | 491.1 / 499.3 | 493.3 / 499.5 |
| Rust 100,000 | 7 | 10,035.5 / 10,426.5 | 8,618.4 / 9,307.0 | 653.8 / 659.0 | 656.0 / 661.6 |

A new body still requires all 50,000 subjects in the larger park. Both
revisions here built the ordinary Rust module on each save. This could
take more than ten seconds. See [Rust previews](rust-save.md) for the
next experiment.

| 1% of 100,000 rows | Saves each | Before | Watch | Before MiB | Watch MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python | 21 | 763.6 / 895.1 | 336.3 / 460.5 | 301.5 / 302.4 | 274.9 / 274.9 |
| TypeScript | 7 | 863.1 / 1,252.2 | 358.0 / 552.8 | 299.9 / 302.1 | 365.7 / 367.8 |
| Rust | 7 | 847.4 / 1,123.0 | 408.5 / 624.2 | 301.9 / 302.7 | 201.0 / 202.9 |

The median improved by 2.27× for Python, 2.41× for TypeScript and 2.07×
for Rust, including indexing and output. At p95 the factors were 1.94×,
2.27× and 1.80×. Python and TypeScript asked 1,000 subjects on every
edit here. Rust asked all 50,000 since it can carry state. All three
benefited from reusing most of the loaded rows.

| First answer | Starts each | Before | Watch | Before MiB | Watch MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python 32 | 21 | 449.6 / 573.7 | 451.5 / 580.2 | 40.0 / 40.5 | 53.5 / 55.5 |
| Python 100,000 | 21 | 1,374.1 / 1,649.0 | 1,174.7 / 1,508.3 | 200.5 / 201.1 | 270.4 / 270.8 |
| TypeScript 32 | 7 | 1,009.6 / 1,130.1 | 981.7 / 1,367.5 | 160.7 / 168.3 | 163.4 / 172.3 |
| TypeScript 100,000 | 7 | 1,730.0 / 2,001.0 | 1,710.7 / 2,310.8 | 200.5 / 201.0 | 253.1 / 253.5 |
| Rust 32 | 1 | 69,480.4 | 70,166.4 | 1,113.9 | 1,093.1 |
| Rust 100,000 | 1 | 70,337.9 | 68,563.9 | 1,084.9 | 1,094.2 |

Python startup changed by +0.4% at the small median and −14.5% at the
large median. Both p95s stayed within the 5% budget. TypeScript cold
medians improved slightly, but the slowest starts grew 21% and 15%.
One start per size cannot establish a bound for Rust.

The largest ratio of p95 memory in these tables was 1.37× on the small
Python start. Keeping more in memory costs space even while waiting for
a save. An earlier version held the TypeScript checker during the first
large load and reached 355 MiB. Watch now releases it before loading a
map of at least 1 MiB and pays to start it again at the next source edit.
The samples give no memory bound for a different rule or map.

### An experiment left out

I tried keeping a digest of unchanged dependencies across edits and
omitting identical, unique findings before grouping the diff. The same
101-save JSON run gave 73.5 / 155.8 ms on 32 rows and 245.5 / 304.5 ms on
100,000. The 51 map edits took 331.7 / 678.9 ms. The small change to the
large rule time and worse map-edit tail did not justify the extra paths.

## Where the time went before the change

On 32 rows, polling and starting the Python worker took 80 and 61 ms
at the median. The native compiler took 2.2 ms. TypeScript spent 210 ms
in its front end. Rust waited 7.8 s for optimized code generation. On
100,000 rows, judging alone took Python 229 ms.

Seven consecutive saves per cell after the first answer. Milliseconds,
**median / p95**. Nearest rank, so p95 is the slowest of seven here.
Each column describes the same kind of source change. Percentiles of
the parts need not sum to the percentile of the whole.

| Source save | Python 32 | Python 100k | TypeScript 32 | TypeScript 100k | Rust 32 | Rust 100k |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Notice and settle | 80.3 / 83.8 | 60.5 / 80.4 | 80.5 / 90.5 | 57.7 / 62.0 | 79.5 / 79.8 | 62.1 / 74.8 |
| Process start | 60.9 / 88.5 | 64.7 / 88.2 | 134.5 / 243.1 | 146.1 / 178.9 | 64.0 / 250.0 | 64.7 / 83.3 |
| Copy and prepare | 26.0 / 64.6 | 34.0 / 40.7 | 37.4 / 41.6 | 36.9 / 50.5 | 24.8 / 34.5 | 21.7 / 28.3 |
| Front end | 15.7 / 17.5 | 17.8 / 21.2 | 210.4 / 240.6 | 248.1 / 275.2 | 197.5 / 217.3 | 187.2 / 218.2 |
| Compile | 2.2 / 3.4 | 2.2 / 4.4 | 1.2 / 9.2 | 1.3 / 1.7 | 2,275.5 / 3,330.5 | 2,028.6 / 2,529.2 |
| Optimized codegen | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 7,792.6 / 8,152.0 | 6,501.0 / 6,894.9 |
| Set up Wasm | 5.8 / 7.6 | 6.0 / 7.5 | 6.3 / 11.6 | 6.6 / 11.9 | 117.5 / 206.6 | 101.7 / 117.2 |
| Run examples | 9.2 / 10.1 | 8.1 / 10.2 | 7.3 / 11.7 | 8.5 / 13.0 | 10.9 / 12.8 | 10.5 / 11.7 |
| Load and link | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Spatial index | 0.003 / 0.004 | 0.005 / 0.006 | 0.004 / 0.004 | 0.006 / 0.006 | 0.004 / 0.006 | 0.006 / 0.009 |
| Judge | 0.236 / 0.266 | 228.6 / 250.4 | 0.168 / 0.211 | 265.7 / 336.7 | 0.266 / 0.418 | 238.4 / 408.4 |
| Diff and write | 0.199 / 0.389 | 34.1 / 51.5 | 0.172 / 0.659 | 31.6 / 59.4 | 0.298 / 0.977 | 33.7 / 63.6 |
| Other | 26.0 / 31.9 | 87.1 / 98.9 | 36.9 / 133.8 | 109.4 / 125.5 | 40.5 / 54.7 | 107.0 / 130.0 |
| **Total** | 225.1 / 301.6 | 564.3 / 608.8 | 546.1 / 644.3 | 922.1 / 1,004.8 | 10,700.6 / 12,070.5 | 9,419.7 / 10,406.1 |
| Peak MiB | 55.5 / 55.8 | 222.5 / 225.8 | 184.1 / 186.4 | 349.0 / 355.5 | 489.8 / 493.1 | 659.5 / 664.6 |

On a **1% map edit**, the original watcher discarded the whole map. Each
answer required another 50,000 subject calls. Again seven saves per row.

| 100k rows | Notice | Examples | Load and link | Spatial index | Judge | Diff and write | Other | Total | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Python | 58.3 / 69.2 | 11.5 / 16.8 | 279.9 / 503.9 | 26.2 / 29.3 | 287.8 / 317.9 | 59.7 / 80.4 | 26.6 / 35.6 | 762.5 / 1,007.9 | 300.2 / 301.1 |
| TypeScript | 45.0 / 72.9 | 11.2 / 14.1 | 328.2 / 535.6 | 27.9 / 37.9 | 333.7 / 478.3 | 85.5 / 146.5 | 36.5 / 50.5 | 902.2 / 1,111.7 | 300.1 / 300.2 |
| Rust | 74.4 / 79.8 | 15.9 / 19.4 | 313.2 / 414.0 | 28.1 / 33.4 | 348.4 / 364.1 | 70.1 / 98.6 | 29.0 / 35.7 | 872.3 / 1,006.7 | 299.3 / 301.0 |

Each series began with **one cold answer**, timed separately.
These are single observations in ms. The private Rust target starts empty.

| Cold answer | 32 rows | 100k rows | Of 100k, load and link | Spatial index |
| --- | ---: | ---: | ---: | ---: |
| Python | 489.2 | 1,449.0 | 626.4 | 30.8 |
| TypeScript | 783.6 | 1,568.2 | 361.3 | 28.0 |
| Rust | 74,986.7 | 73,038.0 | 334.9 | 31.9 |

### Reading the clocks

The [probes](instant_phases.py) run only in the temporary benchmark.
They add overhead. Use runs without `--phases` to compare the watch loop
between revisions.

* Notice includes polling and waiting for the file to settle. Process
  start covers the Python worker through its imports and, for TypeScript,
  Node uptime through the build script's static imports. Copy and prepare
  includes generating the schema classes in the private tree.
* The Python front end imports the trusted rule and builds its declaration.
  **Compile includes lowering** through the native compiler call with line
  information. TypeScript checks, reads and runs the declaration in the front
  end, including its child process. The shared compiler then emits Wasm.
  Neither path runs a separate Wasm optimizer.
* Rust front end sums expansion, resolution, type checking and MIR checks
  of the park Wasm crate. Optimized codegen sums the elapsed time waiting
  for code generation and LTO (`finish_ongoing_codegen` and `maybe_perform_lto`
  from nightly `-Ztime-passes`). This includes emission and can miss work
  overlapping the compiler's main thread. Compile covers the rest of make,
  including Cargo startup, the native declaration binary, linking and schema
  finishing.
* Set up Wasm includes Wasmtime compilation of the rule and any measurements.
  Load includes connecting reverse links. To isolate the lazy spatial index,
  the probe makes a single `judge_near` query before judging. On a source
  edit it finds the tree already built. Judge covers instance start, validation,
  running Wasm on the map and building the native JSON report.
* Diff and write begins at the Python comparison and includes JSON encoding,
  flushing and reading through the final newline. Other is the measured
  remainder, including cleanup of private copies, process teardown, settings,
  file reads and decoding the native report in Python.

## Checking a live verdict

Use the same checkout setup as above. Keep verification runs separate from
timing runs. Each `--once` comparison starts a new process, rebuilds Wasm,
opens the whole map and judges in order with no saved readings. It keeps
only its own previous comparison for the next diff. The original check compared
the bytes on the pipe, including build digests, examples, trial results,
errors, order and the diff. It removes just the operational `calls` counter.
A reduced call count is one of the effects being measured.
For a [Rust preview](rust-save.md) the current driver also removes
`build.preview` and the two different Wasm digests after checking
their form. It keeps the source digests and the rest of the answer.

```sh
.venv/bin/python -m tests.test_watch_edits
.venv/bin/pytest -q tests/test_watch{,_build,_edits,_typescript}.py
.venv/bin/python bench/instant.py --languages py,ts --turns 6 --edits 4 --verify
.venv/bin/python bench/instant.py --languages rs --rows 100000 --turns 1 --edits 1 --verify
```

The [edit test](../tests/test_watch_edits.py) uses four independent park
rules, seeds 42 through 45 and 750 saves per rule. It changes paths,
declarations, profiles, schemas, limits, links, missing values, identifiers,
positions and table membership. Separate tests interrupt a build, replace
a rule during an import and kill the TypeScript checker. The tests use
trusted deterministic rules. They cannot establish that arbitrary code
imported by a rule is independent of the clock or of untracked files
outside the project.

All 3,000 edits matched. Of 533 moves, 517 needed fewer guest calls.
The large and small Python and TypeScript checks matched on 36 answers.
The Rust check matched on a cold load, one rule save and one map save.
Before remapping the private Cargo target in the line tables, the Rust
module digests differed even on two cold runs.

The [mixed park check](full-size.md#second-night) counts calls for
`sign.mount`. On the 100,000-row map it took 30,000 calls to start,
zero on the same map and 145 after the second snapshot. The bytes matched
a separate serial check of all 30,000 signs. With the two snapshots in
place, seven runs of `.venv/bin/python bench/full_size/watch_cache.py 100000`
gave 348.6 / 577.7 ms for the edit and 1,347.3 / 1,378.2 ms for a separate
build and load of the second snapshot. These are evaluator times. They
exclude polling, diffing and writing the answer.
