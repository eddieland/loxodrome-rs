# Asking about a stream

Run `RUNS=33 make bench-along` at the root. Each number is **microseconds per stream**. Edges and lines are per bank. Splitting the same bank into eight lines leaves its turns where they were.

One question finds the least gap. Five add the greatest, mean by length, fraction below 2 m and largest absolute change per meter. Each of the [four rules](rules) makes a single report. The two rules asking five questions fold the answers into one number so all five contribute to the result.

**The two methods ask [different questions](design.md).** The profile pairs equal fractions along the banks and considers the whole curve. The loop tries the nearest place on each opposite line at every drawn position on the first bank. It keeps a new minimum only if it improves by more than 1 mm. For five answers it shares that loop and interpolates between its samples. The comparison measures the cost of the two ways of writing a rule. A clearance rule can change meaning if rewritten this way.

## Native

| Edges | Lines | Profile, one | Profile, five | Loop, one | Loop, five |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1 | 5.75 | 6.36 | 10.54 | 11.51 |
| 16 | 8 | 6.85 | 7.64 | 38.68 | 40.43 |
| 256 | 1 | 38.56 | 46.42 | 135.51 | 153.79 |
| 256 | 8 | 39.53 | 45.66 | 1,556.29 | 1,556.45 |
| 4,096 | 1 | 557.37 | 642.03 | 5,125.28 | 5,303.41 |
| 4,096 | 8 | 556.94 | 634.13 | 274,474.83 | 273,774.61 |

## WebAssembly

| Edges | Lines | Profile, one | Profile, five | Loop, one | Loop, five |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1 | 10.53 | 8.16 | 14.93 | 16.53 |
| 16 | 8 | 14.21 | 8.87 | 53.59 | 79.30 |
| 256 | 1 | 46.20 | 50.37 | 190.70 | 209.69 |
| 256 | 8 | 45.39 | 52.28 | 2,115.34 | 2,172.78 |
| 4,096 | 1 | 618.24 | 690.04 | 5,960.42 | 6,201.12 |
| 4,096 | 8 | 596.78 | 693.80 | 375,518.66 | 375,623.50 |

For 4,096 edges, five questions took 12–16% longer than one across the two hosts and both splits. On the shortest banks the page sometimes timed five faster than one. The one-question module always ran first, so those figures include differences in warmup.

The profile merges both banks once. The first summary finds the extremes, mean and greatest absolute rate together. The threshold costs another pass over the pieces. The loop changes the line it searches at every question on a split bank, losing the engine's reuse of the last projected line.

## How to read the times

These are medians of 33 runs after three warmups on Linux x86-64 with four CPUs available, Rust 1.103.0-nightly and Node 24.22.3. Each host runs the same compiled Python modules, using the usual release and small builds. Each timed call judges an open map including starting the module and collecting the report. Groups of 128, 16 and 2 streams respectively use the same banks. Each stream starts a new judgement with empty profiles. Opening the map, building the module and checking reports are outside the timer. The driver checks every report against the first native run of the same rule. Small differences can be noise, especially as the page warms up.

On the longest split banks the native host counted 2,652,962 steps for one question and 3,353,395 for five, against 351,141,810 for one in the loop. The driver prints steps and calls per stream, omitting the first stream as the host does. Steps include 5,000 per call and [the work along the lines](../../contract.md#profiles-along-lines).

## Existing rules

The [usual six rules](../README.md) use the same files on main at `d8f6c5a` and here. Run `make bench` for the current version. These are **milliseconds to judge the whole map**, median ± median absolute deviation. Four passes per version in alternating order gave 44 samples per version after warmups, seed 42. The full reports before and after an edit matched their original hashes on all three maps.

| Things | Host | Main | With profiles available |
| ---: | --- | ---: | ---: |
| 96 | Native | 1.50 ± 0.07 | 1.31 ± 0.05 |
| 96 | WebAssembly | 2.56 ± 0.17 | 2.48 ± 0.16 |
| 768 | Native | 9.03 ± 0.21 | 8.89 ± 0.18 |
| 768 | WebAssembly | 13.58 ± 0.32 | 13.86 ± 0.51 |
| 6,144 | Native | 71.30 ± 1.23 | 72.27 ± 1.69 |
| 6,144 | WebAssembly | 104.04 ± 3.68 | 104.96 ± 4.88 |

With eight more words to link, even a rule that never used them took longer to start on small maps. The native host now links only the words a module imports. The page reuses the engine's table of public words. The small map improved in both hosts. The differences on the largest map were about 1%, within the variation between runs.

On that largest map opening took 20.86 → 20.80 ms natively and 29.92 → 29.86 ms in WebAssembly. One edit took 0.202 → 0.205 ms and 0.300 → 0.315 ms respectively. The page engine grew by 24,053 bytes before compression.
