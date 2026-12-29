# What the park tests found

## Two differences and an ordering repair

* [One slide, one link repeated three times](overflow.case.json). Counting the links gives a product of 2⁶³ before the rule subtracts the product from itself. Python and JavaScript measure zero. All three modules stop in both hosts on the multiplication. The signed 64-bit check is deliberate.
* [Two links](product.case.json). Both sources and the Python and Rust modules measure 4503599627370497. Both hosts stop the TypeScript module. The [reduced expression](precision.case.json) is `Math.floor(4503599627370497 * 2 / 2)`. The intermediate product is representable as a double, but falls outside the interval where every integer is representable. Keep the [conversion guard](../../RULES.md#where-the-languages-differ).
* [Two rule ids](order.mjs). With `park.Ｚ` and `park.🌳`, Chromium put the tree first for both findings and gaps, even with the modules supplied in reverse order. One slide with an explicit null shows the findings. Adding a slide with an unknown value shows the gaps too. Ordering by Unicode code point now agrees with Python and Wasmtime. Verdicts and default rounding are unchanged.

## After adding the boundary cases

The [replay table](README.md) lists the five small inputs and their generated counterparts. The [gap contract](../../RULES.md#gaps-and-bounds) specifies `missing_value` for an omitted property in a row. In a map of named JSON rows the declared column still exists even when every cell is unknown. Only a missing live column gives `not_in_data`. Each judgement on a repeated link reports its own gap. An empty list falls short of the one required link. A broken list blocks the product at its first missing target.

Run from the repository root. The machine and timing conventions are described [below](#measurement-conditions).

```sh
make test-everywhere seed=0 count=256
LOX_TEST_OUTPUT=target/rechecked/park node tests/everywhere/run.mjs --seed 0 --count 11008 --json target/rechecked.json
.venv/bin/python tests/everywhere/faults.py --review --seed 0 --count 256
```

| Work | Turns | Median (s) | P95 (s) |
| --- | ---: | ---: | ---: |
| Ordinary command with 256 generated parks and 11 fixed replays | 7 warm runs | 28.455 | 29.720 |
| Generated cases only | 43 batches of 256 | 26.14 | 28.30 |
| Incremental rebuild and 256 generated parks | 10 edits | 19.59 | 25.22 |

The complete ordinary command took 28.396, 27.455, 29.003, 28.455, 29.720, 28.437 and 28.623 seconds. Every run returned 240 agreements, eight matching stops and eight specified differences for the generated cases. Separately the replays returned seven agreements, one matching stop and three specified differences. There were no refusals, unfinished comparisons or unexpected differences in either group.

The ordinary command shares one toolchain and browser launch across both groups. It builds 43 programs, up from 38. On this machine its median fell from 31.25 seconds with six replays to 28.455 with eleven. The margin is small. Before changing how the four Rust workers take turns, the comparison alone took 31.74 seconds in one run of `make test-native`. Cold builds or other work can still exceed 30 seconds.

The ordinary command and ten edits used the build scheduler at `4d55f02`. The full run used the same generator and comparison at `d3d0415`, before the Rust scheduling change. It took 1,127.21 seconds while other checks shared the machine. All 11,008 maps were distinct. Seeds 0 through 1375 gave 1,376 programs and 4,128 compiled modules. Of these cases, 10,096 agreed, 456 stopped everywhere for a duplicate partner and 456 had the specified overflow difference. There were no refusals, incomplete cases or unexplained differences. The boundary cases replace some arithmetic variations. The number of distinct Python texts paired with a limit fell from 981 to 908.

### Ten independent edits

**The generated comparisons caught 10 of 10 edits.** Each edit ran alone in a scratch copy. All three clean controls passed. The command took 304.67 seconds including initial builds and controls. A refusal, a failed example or an unfinished case earns no credit. The changed compiler built the WebAssembly for both hosts. The changed engine ran only in Chromium, with Wasmtime as the control.

For a separate check, each of the four saved builds for sum, conversion, gaps and latitude ran against all 11 fixed replays with bundled example checks off. Each changed just its corresponding replay. A final clean run matched all 11 expectations. These replays contribute nothing to the score above.

| Code | Change | Maps differing out of 256 | First seed / park | First path | First field | Seconds |
| --- | --- | ---: | --- | --- | --- | ---: |
| Compiler | Start sum at one | 8 | 12 / 0 | py native | `.findings[].measured` | 15.58 |
| Compiler | Reject exactly 2⁵³ | 8 | 20 / 0 | ts native | `.findings` | 15.57 |
| Compiler | Change `<` to `<=` | 40 | 0 / 0 | ts native | `.findings[].measured` | 15.62 |
| Compiler | Leave after one iteration | 136 | 0 / 0 | py native | `.findings[].measured` | 16.38 |
| Engine | Deduplicate gaps across judgements | 3 | 6 / 7 | py browser | `.gaps[]` | 23.92 |
| Engine | Negate latitude | 40 | 0 / 0 | py browser | `.findings[].at.lat_ndeg` | 23.59 |
| Engine | Require more links than the minimum | 6 | 6 / 0 | py browser | `.findings[].key` | 17.64 |
| Engine | Reverse distances | 24 | 2 / 0 | py browser | `.findings[].measured` | 22.58 |
| Engine | Convert units twice | 40 | 3 / 0 | py browser | `.passed[]` | 25.22 |
| Engine | Leave the hash unescaped | 24 | 2 / 0 | py browser | `.findings[].key` | 21.55 |

## Measurement conditions

The machine ran Linux 6.18.64 x86-64 on an Intel Xeon Platinum 8573C, with a quota of four CPUs and 16 GiB of memory. It ran Python 3.12.14, Node 24.22.3, rustc 1.103.0-nightly (6f5af70d5) and Chromium 156.0.8078.79 on Debian 13. Chromium used a fresh profile with a private pipe. This isolated test environment needed `CHROMIUM_NO_SANDBOX=1` for local trusted inputs. The default leaves the browser sandbox enabled.

Times are wall seconds. Median averages the two central times for even samples. P95 uses nearest rank. Both ordinary checks were timed separately with dependencies already built. The review edits ran after the other builds finished.

## Original run at `42dfec4`

Run from the repository root with the [build tools](../../CONTRIBUTING.md). In this original run the long comparison and fault sweep shared the machine with other builds.

```sh
make test-everywhere seed=0 count=256
LOX_TEST_OUTPUT=target/verified/park node tests/everywhere/run.mjs --seed 0 --count 11008 --json target/verified.json
.venv/bin/python tests/everywhere/faults.py --seed 0 --count 96
```

| Work | Turns | Median | P95 |
| --- | ---: | ---: | ---: |
| Ordinary command, including six fixed replays and 256 cases | 7 invocations | 31.25 | 31.64 |
| Long run, 256 cases at a time | 43 batches | 41.12 | 72.38 |
| Incremental build and 96 cases per edit | 25 edits | 32.18 | 45.78 |

The seven ordinary times were 31.25, 31.31, 31.42, 30.61, 31.64, 30.85 and 30.76 seconds. The 256 cases gave 240 agreements, eight matching duplicate-partner stops and eight expected overflow differences on every turn. This adds a Chromium dependency and extra time to `make test-native`. Cold builds and contention can take much longer. The first batch in the long run took 187.82 seconds while other Cargo builds ran.

The full run took 1,913.05 seconds. Seeds 0 through 1375 produced 1,376 programs (981 distinct combinations of Python text and limit), 4,128 compiled modules and 11,008 distinct maps. **10,096 cases agreed**. Another 456 stopped on a duplicate partner everywhere. The other 456 were signed overflow differences. No cases were refused, unfinished or unexplained. No stop counts as an agreement. The fixed replays are outside these totals. They include both forms of the TypeScript conversion difference.

The fault sweep took 1,146.53 seconds including the initial builds and controls. All 25 changes were detected. One edit took 134.14 seconds while waiting on Cargo. Timings include waiting for builds and exclude installing dependencies. The earlier sweep before adding bundled examples also caught all 25 edits (median 30.78 seconds, p95 47.53). Two earlier attempts failed their initial controls, once on the wording of an overflow stop and once during a concurrent Python extension rebuild. Neither counted as a sweep.

An earlier development run without example checks lost its native executable during a rebuild. It classified 256 cases as unfinished, with 9,856 agreements, 448 matching stops and 448 overflow differences (43 batches, median 49.03 seconds, p95 70.40). The complete run above started again from seed 0. No partial results were combined.

### One fault per build

All three clean controls passed. In the table, `py` and `ts` identify the language compiled to WebAssembly. The native column entries refer to Wasmtime and the browser entries to Chromium. Each row gives the number of affected parks out of 96 and the first witness. For example, the rounded-unit edit changed the first measurement from 815.757875 to 815.75 mm. Reducing the 16 rows to one chute and one pit and simplifying the arithmetic preserved the difference, now 6510.063 against 6510 mm.

| Code | Change | Cases | Seed / park | First path | First field | Seconds |
| --- | --- | ---: | --- | --- | --- | ---: |
| Compiler | Read before guard | 16 | 1 / 0 | py native | `.findings[].key` | 20.40 |
| Compiler | Truncate floor division | 8 | 0 / 0 | py native | `.findings[].measured` | 134.14 |
| Compiler | Let remainder follow dividend sign | 16 | 4 / 0 | py native | `.findings[].key` | 24.73 |
| Compiler | Wrap integer product on overflow | 4 | 10 / 1 | py native | `.stop` | 22.37 |
| Compiler | Continue past break | 24 | 0 / 0 | py native | `.findings[].measured` | 34.70 |
| Compiler | Start loop at one | 48 | 0 / 0 | py native | `.findings[].measured` | 19.97 |
| Compiler | Follow links backwards | 20 | 4 / 0 | py native | `.findings[].key` | 29.40 |
| Compiler | Forget the unit of a literal | 24 | 2 / 0 | py native | `.findings[]` | 28.73 |
| Compiler | Multiply when dividing quantities | 40 | 0 / 0 | ts native | `.findings[]` | 34.69 |
| Compiler | Misidentify a missing value | 56 | 1 / 0 | py native | `.gaps[].reason` | 29.61 |
| Engine | Drop a gap | 56 | 1 / 0 | py browser | `.gaps[].key` | 33.06 |
| Engine | Lose first cause | 40 | 1 / 0 | py browser | `.gaps[].cause` | 45.78 |
| Engine | Blame the column instead of its target | 56 | 1 / 0 | py browser | `.gaps[].about` | 36.83 |
| Engine | Reverse subject order | 28 | 2 / 0 | py browser | `.findings[].subjects[]` | 33.41 |
| Engine | Forget a dependency | 88 | 0 / 0 | py browser | `.reads.extra[]` | 37.32 |
| Engine | Reverse distance ties | 8 | 2 / 0 | py browser | `.findings[].measured` | 34.63 |
| Engine | Read null as unknown | 24 | 4 / 0 | py browser | `.findings[]` | 25.16 |
| Engine | Round before converting units | 12 | 3 / 0 | py browser | `.findings[].measured` | 25.27 |
| Engine | Round positive halves down | 12 | 3 / 0 | py browser | `.findings[].measured` | 30.50 |
| Engine | Round exact readings | 8 | 3 / 0 | py browser | `.passed[]` | 28.98 |
| Engine | Drop passing readings | 8 | 3 / 0 | py browser | `.pass_readings` | 43.13 |
| Engine | Fail on equality | 32 | 1 / 0 | py browser | `.passed[]` | 30.16 |
| Engine | Drop initial emission | 20 | 2 / 0 | py browser | `.findings[].key` | 44.34 |
| Engine | Publish emissions despite later gap | 8 | 5 / 0 | py browser | `.findings[].key` | 32.18 |
| Engine | Accept duplicate emissions | 4 | 11 / 1 | py browser | `.findings[]` | 37.22 |
