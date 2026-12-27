# The cost of judging existing rules

We compared `83b5663` (the package release on main) and the results branch. Both timed builds preceded the Arrow merge. That merge adds a separate column input path. This benchmark opens the same JSON files in both builds. The benchmark uses six existing park rules, with a mix of passes, findings and gaps. The large map gave 4266 findings and 218 gaps. All three hosts agreed on the findings and gaps. Removing just the two new fields from each gap reproduced the original full-report checksums for all three sizes.

## Judging time

Each cell shows main → branch in milliseconds, median ± median absolute deviation. Compare each host with its own baseline. The native and WebAssembly drivers time report assembly too. The Python timer covers the six interpreted rules on an open map.

| Things | Native | WebAssembly | Python |
| ---: | ---: | ---: | ---: |
| 96 | 1.69 ± 0.26 → 1.61 ± 0.10 | 4.01 ± 1.12 → 3.94 ± 1.03 | 3.30 ± 0.31 → 3.06 ± 0.19 |
| 768 | 10.25 ± 0.38 → 10.17 ± 0.60 | 15.98 ± 0.85 → 16.62 ± 1.60 | 24.48 ± 1.20 → 25.60 ± 1.91 |
| 6144 | 78.10 ± 1.79 → 79.96 ± 5.69 | 115.2 ± 4.3 → 127.3 ± 13.0 | 203.9 ± 7.8 → 208.4 ± 8.7 |

## Opening and editing

| Things | Native open | Native edit | WebAssembly open | WebAssembly edit |
| ---: | ---: | ---: | ---: | ---: |
| 96 | 0.651 ± 0.110 → 0.603 ± 0.063 | 0.0189 ± 0.0007 → 0.0191 ± 0.0004 | 1.27 ± 0.44 → 1.08 ± 0.23 | 0.0498 ± 0.0152 → 0.0463 ± 0.0094 |
| 768 | 3.27 ± 0.36 → 3.05 ± 0.20 | 0.0462 ± 0.0009 → 0.0463 ± 0.0006 | 4.59 ± 0.48 → 4.88 ± 0.74 | 0.0646 ± 0.0115 → 0.0646 ± 0.0103 |
| 6144 | 21.79 ± 1.17 → 22.81 ± 1.92 | 0.181 ± 0.021 → 0.195 ± 0.030 | 33.18 ± 1.76 → 36.85 ± 4.48 | 0.336 ± 0.088 → 0.310 ± 0.048 |

## Alternating the builds

The large WebAssembly median rose 10.4% in the batches above. To check whether that persisted, we ran the two builds back to back and swapped the order after each pair. The table gives each build's median judgement time in ms and the median ± median absolute deviation of the differences **within** pairs. Positive means the branch took longer.

| Host | Things | Main | Branch | Paired difference | Slower pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 96 | 1.712 | 1.766 | +0.111 ± 0.435 | 18/30 |
| Native | 768 | 10.514 | 10.315 | −0.522 ± 1.093 | 11/30 |
| Native | 6144 | 77.612 | 78.275 | −0.278 ± 3.081 | 14/30 |
| WebAssembly | 96 | 3.324 | 3.827 | +0.151 ± 0.733 | 26/40 |
| WebAssembly | 768 | 16.169 | 15.899 | −0.703 ± 1.535 | 15/40 |
| WebAssembly | 6144 | 118.694 | 118.824 | +1.412 ± 7.978 | 21/40 |
| Python | 96 | 3.838 | 3.879 | −0.112 ± 1.092 | 14/30 |
| Python | 768 | 28.226 | 26.339 | −1.610 ± 2.104 | 11/30 |
| Python | 6144 | 209.007 | 216.476 | +1.733 ± 19.587 | 16/30 |

The large WebAssembly increase did not persist. All paired shifts were smaller than the spread of the differences. The small WebAssembly map ran slower in 26 of 40 pairs. These measurements cannot rule out a small regression.

For this check both builds ran on CPUs 2 and 3. Native used the second sample of each fresh driver invocation. Python kept a separate interpreter open for each build. Both discarded three warmup pairs. Node kept both engines open in the same process and discarded six warmup pairs per size. It compared the fields shared by the two revisions before and after each edit.

## How to repeat it

Run `make bench` and then `uv run --locked python -m bench.answers` from the root. On the earlier revision use the same [Python driver](answers.py) with that revision's Python environment. Use seed 42. Run the two builds twice in opposite orders, with three warmups and 21 measured runs each time. Set `RUNS=21` for both commands. Pool the 42 samples per cell. Keep the samples in `target/bench` before repeating.

The test machine ran Linux x86-64 on an Intel Xeon Platinum 8573C with a quota of four CPUs. Both builds used the pinned Rust nightly, `CARGO_PROFILE_RELEASE_LTO=false`, Node 24.22.3 and CPython 3.12.14. For the repeat, `taskset -c 2,3` pinned the Node driver and native child, and `taskset -c 2` pinned Python. The timers exclude cross-host comparisons. These runs measure ordinary rules. A rule emitting more measurements has extra work for each candidate and output row.

## Writing from the guide

Two new readers each used the park schema, the guide and one nearby rule. Both ran `make try` twice and passed without revising their examples. The runs checked examples only. The host comparison used the separate [park fixture](../tests/park/results.json).

* The Python reader wrote `slide.posts`. A single call found posts at 500 and 799 mm and passed one at 800 mm. The reader had to infer how a new folder becomes a Python import, whether mandatory geometry needs an unknown-value example and why no map ran by default.
* The TypeScript reader wrote `pit.sand`. At 300 mm it passed. At 299 mm it gave a finding. A known absence of sand gave `cannot_measure`, while omitted depth gave `missing_value`. The reader inferred the `Length` import, implicit ring closure, the default finding location and the unit expected by `fails`.

Both readers waited minutes for a shared build that printed little. The [guide](../AGENTS.md) now covers these points.

## Merge notes

The results branch is based on `a249e01`, after the package and data merges. The package moved the native commands into `judging.rs` and `trying.rs`. The Python command and the named-place binding share `python/src/lib.rs`. The rebase kept both, switched the new fixtures to the packaged compiler and updated the public TypeScript types. The Arrow table already had columns for both identities. The tests check the populated columns and a Parquet round trip.

A dry merge with `limits/flags-and-numbers` at `638baa8` found twelve conflicts. Neither the settings file nor its schema changed on this branch.

| Area | Conflicting paths |
| --- | --- |
| Comparison and replay | `engine/src/judge.rs`, `engine/src/judge_tests.rs` |
| Return handling | `host/src/lib.rs`, `page/rules.mjs`, `loxodrome/src/loxodrome/rules/run.py` |
| Rule vocabulary | `compiler/src/check/calls.rs`, `compiler/src/world.rs`, `typescript/read.mjs`, `loxodrome/src/loxodrome/rules/__init__.py` |
| Guide and tests | `AGENTS.md`, `Makefile`, `tests/pieces.mjs` |

The critical case is a rule returning `1` after several measurements. Call `judge_emitted` first. Only a zero result there can become `judge_nothing`. The other branch stores one `Saved` value per judged pair. Repeated writes would retain only the last candidate. Skip reuse for calls that emit until the cache holds all their readings, including targets, shown coordinates, names and any secondary numbers. Pass each through the limits comparison on replay. Both branches also name an internal method `compare`. Keep the two roles distinct. Test by raising `post.room` from 1500 to 1800 mm and checking that A and B survive and C appears.
