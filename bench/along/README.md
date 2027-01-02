# Asking about a stream

Run `make bench-along` at the root. Each number is **microseconds per stream**, the median of 11 runs after three warmups. Edges and lines are per bank. Splitting a bank into eight lines keeps the same shape.

One question finds the least gap. Five add the greatest, mean by length, share below 2 m and greatest absolute change per meter. In each of the [six clearance rules](rules) there is one report. For five questions the report combines all five results into one number and shows the place of the minimum. Each method shares the work of one walk.

**Nearest and loop ask about the same clearance.** The loop checks the nearest place on each opposite line at each drawn position on the first bank, keeping an improvement over 1 mm. For five questions it interpolates between samples. Nearest considers the whole walk, including where the closest segment changes. Paired measures [something different](design.md) and is here to show what the choice costs.

## Steps to find short rises

Run `make bench-swings`. The [driver](swings.py) compares the park chute
rule in three languages with a compiled Python loop over readings. The
loop tracks just the rises. Each rule pins the largest rise of at least
100 mm over at most 5 m. Two chutes repeat 200, 0, 0, 80, 60, 200, 200
and 100 mm at intervals of 1,000 nanodegrees east on the equator.

Native host steps for the second chute, walking east, including 5,000
per engine call. The driver checks that all four reports agree on each
map and repeats the comparison walking west.

| Edges | Python | TypeScript | Rust | Handwritten Python |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 241,644 | 251,627 | 396,804 | 431,881 |
| 256 | 2,732,532 | 2,742,515 | 5,575,890 | 5,773,625 |
| 4,096 | 42,589,620 | 42,599,603 | 88,428,914 | 91,240,569 |

Rust fills in both places and the offset for each returned reading,
reusing a shared turn. Compiled Python and TypeScript ask for these
only when the rule uses them. The difference depends on how often
the survey turns.

## Surveyed banks

The `survey` rows time the [window and tilt loops](../../docs/windows-and-traces.md#what-a-loop-costs-today).
Both banks fall about 20 %. The first eight edges of the left bank fall
1,250 mm in all, but they cover more than 5 m. Compare `fall_drawn` with
`fall_over` to see the cost of taking exactly 5 m. On this descending bank
`within_five` gives the same fall as `fall_over`. The width varies across
900 mm so the midpoint test sees both narrow and wide stretches.

Compare the `survey fall_over` and `survey fall_change` rows of `make bench-along`
for the exact loop and the engine word. [The second module](fall_change.wat)
calls the engine directly. The driver checks that both report the same fall
and start pin, including on a bank in eight parts.

`bump_drawn` tests drawn centres only. `both_sample` tests local slope
at a midpoint. The proposed rule tests the fall over the next meter.
The [driver](run.mjs) checks all ten answers for both splits. The other
six results are in millimeters except for tilt, in parts per thousand.

| Rule | 16 edges | 256 edges | 4,096 edges |
| --- | ---: | ---: | ---: |
| `within_hundred` | 2,233 | 20,151 | 20,151 |
| `bump_drawn` | 13 | 13 | 13 |
| `tilt_sample` | 84 | 91 | 90 |
| `both_sample` | 2,672 | 9,351 | 9,351 |
| `rise_max` | 61 | 61 | 61 |
| `rise_width` | 778 | 724 | 724 |

## Straight opposite bank

On the 4,096-edge plan with one line per bank, one question about clearance took 2.10 ms against 5.26 ms in the loop natively, and 2.75 ms against 6.09 ms in WebAssembly. The gain was smaller on short banks and much larger with eight lines.

The first bank zigzags. All turns are drawn and the perpendicular meets the opposite bank throughout. Clearance varies linearly along each edge in the plan. The [driver](run.mjs) checks that nearest and loop report the same millimeter result and location for both the single question and the combined five, at every size and split.

### Native on the straight plan

| Edges | Lines | Nearest, one | Nearest, five | Loop, one | Loop, five | Paired, one | Paired, five |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1 | 9.12 | 9.70 | 10.83 | 11.91 | 6.64 | 6.48 |
| 16 | 8 | 10.50 | 10.59 | 38.80 | 40.59 | 6.98 | 7.71 |
| 256 | 1 | 111.95 | 114.30 | 145.26 | 154.77 | 39.19 | 46.08 |
| 256 | 8 | 109.83 | 115.88 | 1,552.24 | 1,565.40 | 44.09 | 45.07 |
| 4,096 | 1 | 2,102.52 | 2,008.96 | 5,259.29 | 5,463.91 | 542.68 | 638.55 |
| 4,096 | 8 | 1,954.45 | 2,043.44 | 283,241.71 | 281,655.31 | 544.44 | 633.71 |

### WebAssembly on the straight plan

| Edges | Lines | Nearest, one | Nearest, five | Loop, one | Loop, five | Paired, one | Paired, five |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1 | 14.30 | 14.09 | 15.32 | 16.79 | 9.62 | 7.84 |
| 16 | 8 | 15.95 | 13.82 | 56.36 | 54.99 | 8.96 | 8.94 |
| 256 | 1 | 127.17 | 127.46 | 199.06 | 209.43 | 50.35 | 51.99 |
| 256 | 8 | 121.61 | 129.07 | 2,183.30 | 2,130.81 | 47.86 | 52.75 |
| 4,096 | 1 | 2,745.32 | 2,514.52 | 6,086.91 | 6,135.35 | 621.76 | 716.83 |
| 4,096 | 8 | 3,301.00 | 2,570.65 | 380,795.31 | 381,439.86 | 652.32 | 688.46 |

## Winding banks

Both banks turn, with their positions staggered. The loop can miss an extremum or a change of slope, so its answers can differ. Each rule must still agree between hosts.

### Native on the winding plan

| Edges | Lines | Nearest, one | Nearest, five | Loop, one | Loop, five | Paired, one | Paired, five |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1 | 9.49 | 10.13 | 10.50 | 11.98 | 5.79 | 6.41 |
| 16 | 8 | 10.39 | 10.67 | 39.72 | 40.65 | 6.71 | 7.38 |
| 256 | 1 | 110.77 | 117.68 | 138.57 | 164.93 | 38.04 | 43.97 |
| 256 | 8 | 112.02 | 118.53 | 1,550.68 | 1,578.22 | 38.68 | 44.62 |
| 4,096 | 1 | 2,204.40 | 2,083.34 | 5,105.01 | 5,337.60 | 534.58 | 622.28 |
| 4,096 | 8 | 1,959.49 | 2,066.09 | 276,961.09 | 271,600.74 | 541.27 | 625.64 |

### WebAssembly on the winding plan

| Edges | Lines | Nearest, one | Nearest, five | Loop, one | Loop, five | Paired, one | Paired, five |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1 | 11.57 | 12.26 | 15.11 | 17.74 | 7.54 | 7.73 |
| 16 | 8 | 11.94 | 13.01 | 53.89 | 55.23 | 8.23 | 8.87 |
| 256 | 1 | 126.08 | 133.82 | 185.02 | 200.73 | 43.89 | 47.98 |
| 256 | 8 | 130.36 | 133.16 | 2,168.25 | 2,164.96 | 43.01 | 50.63 |
| 4,096 | 1 | 2,621.82 | 2,658.93 | 5,634.61 | 6,071.19 | 609.16 | 700.35 |
| 4,096 | 8 | 2,611.23 | 2,637.34 | 386,524.43 | 384,721.35 | 610.79 | 725.91 |

At 4,096 edges on the winding plan, going from one question to five adds about 5% on the split banks natively and 1% in WebAssembly. With one line per bank the native median fell by 5% and the WebAssembly median rose by 1%. Pairing costs much less when it answers the right question.

## What the times include

The first summary computes the minimum, maximum, mean and largest absolute rate together. A threshold costs one more pass over the pieces. A split scarcely changes this work. The loop keeps changing which line it searches on a split bank, losing the engine's reuse of the last projected line. A bank folded back on itself many times can defeat the nearest search's shortcuts.

On the longest split winding banks the native host counted 7,651,082 steps and 58 calls for one question and 8,514,555 steps and 67 calls for five. The loop took 351,141,810 steps and 69,811 calls for one. The driver prints both counts per stream, skipping the first stream as the host does. Steps include 5,000 per call and [the work along the lines](../../contract.md#profiles-along-lines).

Both hosts run the same compiled Python modules on Linux x86-64 with a quota of four CPUs, Rust 1.103.0-nightly and Node 24.22.3, using the release and small builds. Each timed call judges an open map including starting the module and collecting the report. Groups of 128, 16 and 2 streams respectively use the same banks. Each stream starts a new judgement with empty profiles. Opening the map, compiling and comparing reports are outside the timer. Each report must match the first native run for its rule. The one-question module runs first. Warmup and variation can make five questions look faster than one.

## Existing rules

The [usual six rules](../README.md) use the same files on main at `d8f6c5a` and here. Run `make bench` for the current version. These are **milliseconds to judge the whole map**, median ± median absolute deviation. Four passes per version, reversing the order between pairs, gave 44 samples per version after warmups, seed 42. The full reports before and after an edit matched their original hashes on all three maps.

| Things | Host | Main | With profiles available |
| ---: | --- | ---: | ---: |
| 96 | Native | 1.48 ± 0.04 | 1.34 ± 0.07 |
| 96 | WebAssembly | 2.53 ± 0.27 | 2.69 ± 0.40 |
| 768 | Native | 9.34 ± 0.21 | 9.01 ± 0.20 |
| 768 | WebAssembly | 13.79 ± 0.34 | 13.70 ± 0.45 |
| 6,144 | Native | 72.40 ± 1.90 | 72.17 ± 1.87 |
| 6,144 | WebAssembly | 106.53 ± 6.39 | 105.32 ± 3.93 |

The native host links only the words a module imports. The page reuses the engine's table of public words. The page engine grew by 32,571 bytes before compression compared with main.

On the largest map the differences in judging were smaller than the variation within each run. Opening took 21.16 → 20.92 ms natively and 30.04 → 30.00 ms in WebAssembly. One edit took 0.199 → 0.204 ms and 0.308 → 0.309 ms respectively.

The small WebAssembly map took 0.16 ms longer to judge in the table. We repeated the two smaller maps with 30 warmups and 101 timed runs, twice per version in opposite order. The small map then took 2.26 ms on main and 2.20 ms here. A single edit on the medium map took 0.052 and 0.053 ms respectively. The small differences are sensitive to warmup.
