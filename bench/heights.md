# Opening and judging with finer heights

The [choice of height unit](../docs/heights.md) adds 4 bytes per vertex to the open map, whether the height is known or missing. The position batch also grows by 4 bytes per vertex while opening. The old millimeter arrays on disk can stay as they are.

## An existing map and existing rules

Times in milliseconds, median ± median absolute deviation. The baseline is `a249e01`, the merge of `data/shapely-and-arrow`. Each host used the same six compiled rule modules from the baseline for both builds. Each opened the same JSON and judged 6,144 things. Both reproduced the stored reports before and after an edit for all three map sizes. The large map still gave 4,266 findings and 218 gaps before the edit.

| Host | Open before | Open after | Judge before | Judge after |
| --- | ---: | ---: | ---: | ---: |
| Native | 34.50 ± 4.35 | 39.85 ± 5.50 | 109.91 ± 16.01 | 121.56 ± 13.75 |
| WebAssembly | 56.26 ± 8.06 | 52.98 ± 9.33 | 180.10 ± 21.38 | 166.36 ± 20.00 |

Native opening rose by 5.35 ms and judging by 11.65 ms in the combined sample. The new native build took 45.50 ms to open in one pass and 36.09 ms in the other. Judging fell from 130.53 to 106.35 ms across those passes. WebAssembly medians fell by 3.28 and 13.74 ms. The variation is large enough that these runs do not establish a consistent change in speed. The page engine grew from 1,141,926 to 1,145,993 bytes.

## Heights on every vertex

Each cell gives the median of three batch medians in milliseconds and their range in parentheses. The [Python benchmark](heights.py) opens 8,192 two-point lines and judges `chute.steep` from Python source. Every line is about 200.04 mm long. The first two rows use the same heights in both builds, with alternating drops of 140 and 141 mm. Exactly 4,096 findings report 705 mm per meter, with no gaps. The last two rows use 140 and 140.2 mm, giving 4,096 findings of 701. The old table reader converted the top of 12.3458 m to 12.346 m. Both possible ends, 12.2058 and 12.2056 m, became 12.206 m. It returned zero findings on the fine table. The Arrow input uses an XYZ WKB column with Z in meters. For fine heights, the new reader also pays for reporting 4,096 findings when judging. Use the first two rows to compare speed at equal output.

| Input | Open before | Open after | Judge before | Judge after |
| --- | ---: | ---: | ---: | ---: |
| JSON rows, `heights_mm` | 22.11 (21.33–23.80) | 25.96 (23.92–33.39) | 128.87 (126.62–155.49) | 157.84 (148.13–228.91) |
| Arrow, same heights | 45.10 (41.47–62.45) | 65.70 (43.08–72.10) | 146.86 (127.83–154.06) | 212.14 (128.79–214.59) |
| JSON rows, `heights_um` | unsupported | 24.25 (20.62–24.35) | unsupported | 136.37 (128.60–179.18) |
| Arrow, fine heights | 53.66 (39.94–60.78) | 42.68 (36.18–72.21) | 64.61 (55.47–82.98) | 142.58 (130.62–145.45) |

On the existing inputs, Python medians rose for both opening and judging. In the middle batch, though, the same Arrow workload opened in 62.45 ms before and 43.08 ms after. Judge times on that batch were 154.06 and 128.79 ms. Treat the differences as observations on this machine.

## Reproduce

Linux x86-64 on AMD EPYC 9V74 with a four CPU quota. Rust 1.103.0-nightly (6f5af70d5), Node 24.22.3, Python 3.12.14, NumPy 2.5.5 and PyArrow 27.0.0. Input generation, module loading and constructing the Python judge are outside the clocks. Opening includes input conversion. Judging includes producing the report. Run each benchmark on its own.

* In both checkouts run `CARGO_PROFILE_RELEASE_LTO=false make bench-build`. Use the baseline's six `target/bench/*.wasm` files and `schema.json` in both. Keep each checkout's own `page/engine.wasm` and native executable. Run `node bench/run.mjs` with seed 42 in both orders. Combine the two sets of 11 timed samples per build from `target/bench/large.{native,wasm}.json`. Each set follows three warmups.
* Use the same `bench/heights.py` in both checkouts with the release Python extension for each and the table dependencies installed. Run `python -m bench.heights` in each. For fine input, run `python -m bench.heights --old-reader` on the baseline and `python -m bench.heights --fine` in the new one. The old reader can only open the Arrow version. Each reports 11 samples after three warmups. Run three batches, reversing the order of the builds for the middle one.

## Two readers using only the guides

Two independent readers worked outside the checkout. Each brought heights in meters with four decimal places and checked examples at 500 µm, at 501 µm and with height missing. Both got a pass, a finding and a gap respectively.

* The Shapely reader compared the ends of two rails. From 12.8901 to 12.8906 m passed. From −0.3146 to −0.3140 m gave one finding of 600 µm.
* The Arrow reader checked end heights of 0.0004, 0.0005, 0.0006 and 0.7654 m. Only the last two gave findings. The reader had to know how to pack a 3D line as ISO WKB. The [table guide](../docs/tables.md#a-line-with-heights) now includes the encoding and a test runs both versions of the example.

The distinction between `Judge.all()` and the CLI was easy to miss. A judge running a single trial rule returns its findings directly. The CLI groups trial findings under `tried`. The guide now explains where to look.

## Merge checks

The height branch starts from the tree at `6897f18`, merged unchanged as `a249e01`. Trial merges with `git merge-tree` were clean against each branch separately. Check example drawing in `engine/src/example.rs`, rule declarations and the piece tests when bringing all three together. The height changes keep the existing settings and report formats. In the engine’s Rust API, the position column is now `Batch.heights_um` (i64) and the height accessor is `Map::height_um` (optional f64). The rule interface is unchanged. A schema that already uses the new reserved name `heights_um` for a property or alias must rename it.

At `638baa8` (settings) and `72724de` (results), merging those two branches with each other produced conflicts in the following files.

* `engine/src/judge.rs`, `engine/src/judge_tests.rs`, `host/src/lib.rs` and `page/rules.mjs`
* `compiler/src/check/calls.rs`, `compiler/src/world.rs`, `typescript/read.mjs`, `loxodrome/src/loxodrome/rules/__init__.py` and `loxodrome/src/loxodrome/rules/run.py`
* `AGENTS.md`, `Makefile` and `tests/pieces.mjs`
