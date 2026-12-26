# Time on invented maps

Each cell is **compiled engine / plain Python** in milliseconds per whole map. Bold means the engine median was slower. The last two columns count judgments and findings on the largest map. A record may supply a vertex or a linked target instead of being judged itself.

At 100,000 records the engine took longer on **ID09, JO08, JO15, LL10, OI05 and QG18**. The largest gap was ID09 at 279.27 ms against 32.40 ms. JO08 was close on the small components used here. Its behavior on a single long chain is much worse.

| Rule | 1,000 | 10,000 | 100,000 | Judgments | Findings |
|---|---:|---:|---:|---:|---:|
| [AT11](rules/at11.py) | 0.49 / 1.43 | 3.92 / 14.12 | 41.67 / 156.12 | 25,000 | 8,333 |
| [AT14](rules/at14.py) | 1.72 / 5.26 | 14.06 / 54.11 | 158.33 / 581.46 | 14,284 | 4,081 |
| [AU03](rules/au03.py) | 1.04 / 5.04 | 7.48 / 40.85 | 77.98 / 537.86 | 16,666 | 11,110 |
| [ID09](rules/id09.py) | **1.79 / 0.19** | **25.48 / 2.36** | **279.27 / 32.40** | 100,000 | 66,666 |
| [JO08](rules/jo08.py) | **8.31 / 1.60** | **19.83 / 19.20** | **217.80 / 206.01** | 99,999 | 33,333 |
| [JO15](rules/jo15.py) | **1.37 / 0.76** | **21.54 / 3.59** | **155.44 / 45.15** | 100,000 | 33,333 |
| [JO32](rules/jo32.py) | 0.45 / 1.60 | 3.52 / 17.14 | 35.50 / 199.04 | 14,285 | 4,762 |
| [KR01](rules/kr01.py) | **1.49 / 0.63** | **7.41 / 6.75** | 87.38 / 92.68 | 49,998 | 14,285 |
| [KR08](rules/kr08.py) | 0.41 / 0.42 | 3.84 / 4.74 | 36.80 / 65.15 | 36,841 | 5,263 |
| [LL01](rules/ll01.py) | **0.50 / 0.26** | **4.15 / 3.51** | 46.07 / 46.58 | 30,000 | 10,000 |
| [LL02](rules/ll02.py) | 0.69 / 2.43 | 5.54 / 23.46 | 68.91 / 250.93 | 25,000 | 16,666 |
| [LL03](rules/ll03.py) | 0.71 / 2.31 | 4.59 / 5.70 | 54.17 / 75.66 | 30,000 | 10,000 |
| [LL10](rules/ll10.py) | **1.14 / 0.18** | **9.96 / 2.33** | **101.17 / 40.54** | 49,997 | 14,285 |
| [OD06](rules/od06.py) | 1.59 / 3.40 | 13.33 / 39.27 | 145.64 / 372.45 | 33,333 | 11,111 |
| [OD08](rules/od08.py) | 0.79 / 9.63 | 7.53 / 108.25 | 83.26 / 1096.68 | 33,333 | 22,222 |
| [OD27](rules/od27.py) | **0.60 / 0.47** | **5.81 / 4.80** | 53.70 / 62.21 | 19,046 | 9,523 |
| [OI05](rules/oi05.py) | **0.75 / 0.39** | **6.88 / 4.29** | **71.91 / 63.39** | 16,666 | 11,110 |
| [OS01](rules/os01.py) | 1.26 / 3.48 | 11.86 / 39.93 | 122.48 / 438.30 | 7,692 | 5,128 |
| [OS05](rules/os05.py) | 0.62 / 3.06 | 5.17 / 27.84 | 57.99 / 317.52 | 8,823 | 5,882 |
| [OS21](rules/os21.py) | **0.73 / 0.35** | **4.86 / 4.37** | 48.76 / 55.21 | 23,529 | 11,764 |
| [QG09](rules/qg09.py) | 1.03 / 2.15 | 10.14 / 26.29 | 97.73 / 286.94 | 9,090 | 6,060 |
| [QG16](rules/qg16.py) | 0.48 / 2.00 | 4.19 / 20.52 | 40.90 / 226.20 | 18,750 | 6,250 |
| [QG17](rules/qg17.py) | 0.36 / 4.32 | 3.00 / 51.32 | 31.76 / 500.02 | 8,823 | 2,941 |
| [QG18](rules/qg18.py) | **0.71 / 0.22** | **6.01 / 2.32** | **70.55 / 33.10** | 41,666 | 16,666 |

KR01, LL01, OD27 and OS21 also took longer at both smaller sizes. Three observations per cell are enough to show large differences. The 46.07 vs 46.58 ms result for LL01 is effectively a tie. See the [individual nanosecond samples](timings.csv) for variability.

## Why the result changes

Cheap decisions have little work to amortize typed reads, the call across the host boundary and construction of a full engine finding. For example, ID09 produces 66,666 findings at 100,000 records. Python returns a dictionary of IDs and measured values. The engine also supplies locations, severity, named subjects and limits. I did not isolate a cost per field.

The other direction matters too. QG17 constructs Shapely polygons and envelopes inside the Python loop. Loxodrome gets a supplied validity flag and uses small scalar loops on linked coordinates. OD08 compares an explicit quadratic solution with NumPy's general roots routine. AU03 compares a fixed three-axis iteration with a NumPy eigensolve per sample. These results compare the particular programs here. They cannot establish a general speed advantage over GEOS, NumPy or a vectorized application.

## Hold 1,000 stream nodes fixed

[stress.py](stress.py) divides them into acyclic chains of equal length. The number of findings is always zero. The engine visits the component from every node, using list membership in each walk. The reference repeats the walks with a set. Both avoidable costs disappear with a single strong-component pass over the network.

| Vertices per chain | Engine ms | Python ms |
|---:|---:|---:|
| 2 | 0.7332 | 0.8682 |
| 10 | 1.4107 | 2.0502 |
| 50 | 6.4727 | 8.4527 |
| 100 | 16.8704 | 15.6996 |
| 200 | 49.4707 | 28.5618 |
| 500 | 370.8397 | 72.8041 |
| 1000 | 1003.2745 | 144.3376 |

On a single chain the compiled check takes 1,003 ms against 144 ms. That is about 6.95 times as long. **Do not run a map-wide reachability algorithm from every feature.** Prepare component labels once and keep the unresolved frontier. [Stress measurements](chains.csv)

## Protocol

1. [bench.py](bench.py) reads the same schema and serialized examples the compiler used. It checks [plain.py](plain.py) against all 194 hand-written expectations, including no verdict, before timing. The engine's own checks also verify expected reasons and finding positions.
2. Each rule gets a separate map of exactly 1,000, 10,000 or 100,000 rows across its schema tables, with one local coordinate frame per independent neighborhood. Repeat the good, bad and one complete awkward case in that order, remapping IDs, references and display anchors. The one-based third example number is in the CSV. Finish an incomplete tile with unused survey points, fewer than the size of the next fixture. The largest maps cover many tiny disconnected neighborhoods. They do not model a single dense city. KR08 has one seed per independent neighborhood.
3. Open the map and compile the module outside the timer. Index Python rows by ID outside the timer too. Both evaluators start with prepared links, windows and candidates. Both QG09 timers start **after** the union has supplied its faces. No loading, GEOS union, serialization to disk, compiler, startup or example-check cost is charged. Python constructs Shapely objects from the same coordinates during judgment.
4. Run once to warm up, then three times serially on the same input. Report the median. The [Rust timer](timer/main.rs) times the public host's `Rule::all()` through result construction. Python times `Plain.run` with `perf_counter_ns`. Verify the final native report and every Python result by subject or link key and measured value against the generated expectations. Reject missing, additional or duplicate native findings. The full-size maps use complete inputs, with skips exercised separately by the tests.
5. Run `./check.sh` and `./benchmark.sh` as in the [README](README.md). The measurements used Linux x86-64 on a shared Intel Xeon Platinum 8370C, a four-CPU quota, the repository's pinned Rust nightly, release builds with thin LTO, CPython 3.12.14, Shapely 2.2.0, NumPy 2.5.5 and SciPy 1.18.1. OpenBLAS used one thread. No CPU pinning or load isolation.
