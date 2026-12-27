# Opening a sound park

Compare `4a21294` with the first recovery implementation on `judge/bad-rows` on the same Linux worker. Use the park layout
from `make test-native` and [draw](maps.mjs) with seed 42 and 16, 128 and 1024 groups.
Each group has six things. The input texts are `JSON.stringify(draw(42, groups).rows)`.

## Opening time in milliseconds

Swap which version goes first after each pair. The two time columns are medians.
The last columns describe **within-pair** differences, branch minus base. The
spread is the median absolute deviation around that difference. The interval is
a two-sided confidence interval of at least 95% for the median from the sign test.

| Host | Rows | Base | Branch | Change ± spread | Interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 96 | 0.773 | 0.569 | -0.219 ± 0.263 | [-0.799, -0.025] |
| Native | 768 | 4.576 | 3.956 | -0.530 ± 0.570 | [-1.250, +0.491] |
| Native | 6144 | 40.679 | 42.054 | -1.804 ± 6.473 | [-10.741, +9.191] |
| WebAssembly | 96 | 2.118 | 2.984 | +0.275 ± 0.896 | [-0.148, +0.856] |
| WebAssembly | 768 | 10.235 | 9.795 | -0.482 ± 1.666 | [-1.403, +0.708] |
| WebAssembly | 6144 | 58.181 | 53.332 | -3.949 ± 8.830 | [-13.515, -0.842] |
| Python | 96 | 1.205 | 1.214 | +0.140 ± 0.361 | [-0.235, +0.226] |
| Python | 768 | 8.736 | 8.284 | -0.429 ± 1.121 | [-1.076, +0.686] |
| Python | 6144 | 88.121 | 85.573 | -4.620 ± 17.540 | [-9.703, +12.772] |

None of the nine paired intervals shows a measurable slowdown. The smallest
WebAssembly map has a positive paired median and the interval spans zero.
The worker showed substantial variation even with the build paused. These
bounds describe this run, and small changes may be hidden in the noise.
A preliminary run during compilation also gave intervals spanning zero in
all nine cases.

## Repeating the comparison

Exclude file I/O, teardown, rule loading and judging. Use the same modules, data
and compiler on both revisions. Time the complete open call at each boundary.

- **Native** uses Rust nightly 2026-12-26, release with thin LTO. In a small
  executable depending only on the engine, time `Schema::read`, `Map::new` and
  `rows::edit` together with `Instant`. Check that `map.problems()` is empty.
  Run 16 pairs of processes. Each measures all three sizes in order, six opens
  each. Take the median of the last four per size. Use sorted differences 4 and
  13 of 16 as bounds (one-based).
- **WebAssembly** uses the small build of `page/engine.wasm` in Node 24.22.3.
  Load both cores first. Use `performance.now()` around `openMap(core, layout, text)`.
  Drop the map between calls. For each size run six warmup pairs and 30 timed
  pairs. Use differences 10 and 21 of 30 as bounds.
- **Python** uses CPython 3.12.14 and the two release extensions. Load the same layout
  and parsed dictionaries once in separate processes. Alternate the calls to
  `Map.of_rows(schema, data)` and take `perf_counter()` times in each process.
  This includes encoding the dictionary. Use the same warmups and pairs as in Node.

## Checking the noisy runs

A second 30-pair check of main-thread CPU time during compilation showed one
possible regression. WebAssembly at 768 rows cost an extra 0.806 ms per open
[+0.134, +2.575]. None of the other eight intervals was wholly positive.
These used Node's `process.threadCpuUsage()` and Python's `time.thread_time()`
around the dictionary call and the extension reading the original JSON.

To check that signal, pause compilation and measure WebAssembly again with
both clocks. Average 16, 5 and 1 opens per batch respectively, excluding drops.
Discard ten warmup pairs and alternate the running order for 61 measured pairs.
Use sorted differences 23 and 39 as bounds. The extra cost at 768 rows did
not repeat. Values are paired median changes in milliseconds per open.

| Rows | Wall time [interval] | Thread CPU [interval] |
| ---: | ---: | ---: |
| 96 | -0.161 [-0.233, -0.061] | -0.239 [-0.250, -0.002] |
| 768 | -0.198 [-0.753, +0.201] | -0.001 [-0.800, +0.326] |
| 6144 | -1.522 [-4.298, +1.260] | -3.995 [-4.163, -0.017] |

## Verdict bytes

Compare raw `lox-judge` stdout, Python `json.dumps` of the report and the page's
`JSON.stringify` with the corresponding bytes from the base. No sorting, dropped
fields or whitespace changes. Use the park's Python rules, compiled for native
and page, in this order. Run `post.near`, `post.load`, `post.clear`, `post.room`,
`net.tested`, `chute.ends` and `chute.run`.

| Rows | Findings | Gaps | Identical reports |
| ---: | ---: | ---: | ---: |
| 96 | 78 | 9 | 3 of 3 |
| 768 | 637 | 56 | 3 of 3 |
| 6144 | 4982 | 536 | 3 of 3 |

The changed process status is checked separately. The existing byte fixtures in
[results.mjs](../tests/results.mjs) and [test_results.py](../tests/test_results.py)
also cover the single pair.

## Recheck after merging the result key builder

Repeat with separate builds after the merge from `dd62901`. The new result
keys use `@` for an emitted target, so compare each host with its own
`dd62901` output. The same nine comparisons matched, with the counts above.
All 13 defect cases also ran with the new problem codes, keys and places.

Use the same paired procedure with other builds stopped. Native and
WebAssembly use fresh `dd62901` reference binaries. Python uses the original
`4a21294` release extension for timing. The intervening changes to Python
rule execution left the reader and `Map.of_rows` unchanged. The Python byte
comparison uses the rebuilt `dd62901` extension.

| Host | Rows | Base ms | Branch ms | Paired change ms [interval] |
| --- | ---: | ---: | ---: | ---: |
| Native | 96 | 0.766 | 0.667 | -0.029 [-0.346, +0.356] |
| Native | 768 | 5.541 | 5.190 | -0.206 [-2.390, +1.932] |
| Native | 6144 | 50.822 | 46.379 | -5.307 [-20.027, +15.555] |
| WebAssembly | 96 | 4.216 | 3.765 | -0.468 [-1.462, +0.421] |
| WebAssembly | 768 | 8.577 | 8.763 | +0.383 [-0.253, +1.050] |
| WebAssembly | 6144 | 92.732 | 81.710 | +0.884 [-12.281, +8.632] |
| Python | 96 | 1.409 | 1.467 | +0.084 [-0.225, +0.370] |
| Python | 768 | 11.305 | 11.367 | -0.563 [-1.669, +1.685] |
| Python | 6144 | 107.532 | 113.221 | -4.968 [-8.666, +1.758] |

All nine intervals contain zero. This worker cannot resolve small differences.
The timings cover sound input only. A malformed row can require a second
decode, and a piece carries the evidence for missing rows.

## After the missing-table review

Compare `1288373` to `da476d5` in Node with the same seed and sizes. Both
WebAssembly engines use the small profile with LTO off, optimisation level
1 and 16 code generation units. Use each engine's layout because removing
name aliases changed the schema digest. Take main-thread CPU time around
`openMap` with the 6 warmup and 30 alternating measured pairs above.

| Rows | Reviewed ms | Revised ms | Paired change ms [interval] |
| ---: | ---: | ---: | ---: |
| 96 | 3.858 | 3.838 | 0.000 [-0.201, +0.150] |
| 768 | 8.316 | 8.004 | +0.005 [-0.889, +0.474] |
| 6144 | 86.314 | 75.323 | -4.268 [-16.524, +0.508] |

All three intervals include zero. A run during the native build also gave
intervals spanning zero. The worker is noisy, especially on the largest map.

Compare the seven rules above compiled from TypeScript against each layout.
Use the revised rule sources on both engines to isolate the engine change.
`JSON.stringify` of each report matched byte for byte, including the counts
above. This recheck covers WebAssembly in Node. The earlier release timings
for Python and native are separate measurements.
