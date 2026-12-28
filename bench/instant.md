# From a saved rule to a verdict

The command here is `lox watch`, running the park's **post.clear** in
[Python](../tests/park/rules/post_clear.py), [TypeScript](../tests/park/rules/post_clear.ts)
and [Rust](../tests/park/rules/post_clear.rs).
It already keeps the map on a source save. Its Python path builds with line information,
runs the examples and judges the map. It skips the formatter and external type checker
used by some other commands. Timings of a separate `make try` include different work.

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

## Where the time went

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
only its own previous comparison for the next diff. The check compares
the bytes on the pipe, including build digests, examples, trial results,
errors, order and the diff. It removes just the operational `calls` counter.
A reduced call count is one of the effects being measured.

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
a separate serial check of all 30,000 signs.
