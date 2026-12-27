# The next compiler

## 1 · Two rules walk up to a post

Post P stands 221 mm from a frame it doesn’t carry. The next frame has lost its list of posts.
[Clear](../tests/park/rules/post_clear.py#L18) reports the first one.
[Room](../tests/park/rules/post_room.py#L10) owes us an answer about **every** nearby frame.
It throws away the finding and reports one gap.

**One search can serve both. Each rule needs its own stopping point.**
The compiler can recognise safe shapes. The folder can match searches. The engine can decide whether a sweep pays on this map. **Keep today’s compiler for now.**

```text
Today  Python or TS tree → type + Wasm ops ─────┐
       Rust → rustc ────────────────────────────┴→ module → judge

Later  Python or TS tree → same pass ┬→ optional plan → group ─┐
                                     └→ module ────────────────┼→ judge → trace
       Rust → rustc ──────────────────→ module ────────────────┘
```

Of 25 park rules, **12** fit the proposed test on paper (66 of 105 examples), **one** after a small change (8).
Keep six complex rules scalar and leave six failure tests alone. Only Clear and Room can share a spatial search.

### Experiment 1 · How much does one search buy?

Both rules on an indexed map with one slide per post. Whole runs in ms. The last column repeats all three in µs for one affected post after moving a slide, starting the modules afresh.

| Host and posts | Modules | Share only | Joint sweep | One post (µs) |
|---|---:|---:|---:|---:|
| Native 10k | 82.4 | 78.4 | 43.7 | 128 / 132 / 7.8 |
| Native 100k | 972 | 891 | 430 | 117 / 137 / 8.2 |
| Wasm 10k | 110 | 121 | 49.9 | 158 / 201 / 38.8 |
| Wasm 100k | 1,034 | 974 | 514 | 210 / 154 / 24.7 |

**Columns** batch posts for one rule. **Sharing** reuses work across rules. The hand-built sweep does both and skips guest calls and fuel accounting. **SIMD** would do several calculations per instruction. We didn’t try it.

**Sharing alone saved 8% and 6% at 100k** and sometimes lost. The joint sweep saved about half at 100k, even winning at four posts. A gain worth chasing (10 ms and 10%) began around **2,000–4,000 posts** on this sparse map. After one edit the index rebuild dwarfed judgement. Keep that call scalar.

On **100,000 rows** Clear spent 36% searching, 13% measuring and about 5% crossing into and out of Wasm (Python module, native host). Warm save to verdict took 1.02 s in Python, 2.22 s in TypeScript and 9.51 s in Rust. Python compilation itself took 2.5 ms.

A replay with [busy-day settings](../tests/park/room.toml) shows what an explanation could say.

> No other post within 300 mm. The first frame, S, hangs from Q. Its nearest point is 1,658,614 µm away, rounded to 1,659 mm. Clear needs 1,500 mm, so P passes. Room needs 1,800 mm, so it reports `post.room/P@S`.

<details>
<summary>Experiment 1 · What ran, what broke and how to repeat the comparison</summary>

Disposable builds from `129ed49` on Linux, EPYC 9V74, one pinned worker. Both hosts ran the same Python-built modules. Native used Wasmtime 51 (release, LTO off). The page engine used Wasm (small build, Node 24). Time from indexed map to both sorted reports includes starts and excludes cross-rule assembly and display. Medians of nine rounds after two warm-ups, reversing test order each round. Each single-post sample averages 25 trials. Five edit samples.

**Share first.** In the engine alone, retain ordered (distance, id) pairs and empty results for the same snapshot, subject and kinds. Run Room first at 2.1 m. After Clear’s own checks, return the prefix through 2,000,000 µm. The post search at 300 mm stays separate. The normal folder and the modules column run Clear first. It gave 0 hits on 16 posts. Reversing it gave 16. The cache served one reader. Its cost grows with the number of posts plus stored hits. With 9,998 posts paired off 1,000 nanodegrees apart, just two of 10,000 answers were reused.

**Then sweep.** Two hand-written plans fill columns of hits, distances and link membership in blocks of 256 with one tree query per post. Flag crowded posts. Find each needed nearest point once. Clear takes the first qualifying frame. Room emits for all of them. Both use today's comparisons and reporting. Cut maps and resource limits remain untested.

**Map.** Start at the equator, 400 columns, 100,000 nanodegrees apart on both axes. For each post put a slide from −9,000 to +9,000 east of it at repeating north offsets 15,000, 10,000, 17,800, 18,500, 15,800, 16,800, 17,000, 7,000, 21,000, 16,000. Each slide names the next post cyclically. Indices ending in 7 name their own post. Empty net table. Each rule flags one post in ten. Move S0 to 9,000 north. Only P0 lies in the union of old and new post neighbourhoods.

Per-rule findings, gaps and `not_in_data` matched before and after the edit, including order, reasons, keys, names and places. Patching in the new results matched a full rerun. In Node, turning on read logs exposed a bug. With the busy-day profile the plan lost two of Clear’s three reads and its trace quoted 1,500 mm for Room. I replayed each search's exact touches, closed calls before switching rules and traced [the real comparison](../engine/src/judge.rs#L1137). The tables use that correction with logging off.

With logging on, both paths then matched the modules on 20 projections of five examples, 256 seeded tiny parks and eight hand-written cases including ties, escaped ids and a missing link after an emission. Two more maps with omissions or a missing table required scalar execution. This is evidence for two plans, far short of a general proof.

Compare blocks of one and 256 for batching including temporary storage. Compare the two 256s for sharing. The repair computes [the nearest point](../tests/park/rules/post_clear.py#L21) just once in Python. Times in ms. Edit includes the old search, index the new one. Hot keeps both modules running for one post.

| Host and posts | Separate 1 → 256 | Together 1 → 256 | Repair → also share | Edit + index | Hot (µs) |
|---|---:|---:|---:|---:|---:|
| Native 10k | 53.6 → 53.6 | 48.0 → 43.7 | 73.5 → 83.0 | 1.7 + 5.5 | 10.5 |
| Native 100k | 650 → 519 | 492 → 430 | 853 → 808 | 13.7 + 51.6 | 11.2 |
| Wasm 10k | 78.5 → 71.4 | 66.4 → 49.9 | 125 → 94.2 | 1.2 + 7.6 | 53.6 |
| Wasm 100k | 717 → 648 | 623 → 514 | 908 → 977 | 14.1 + 122 | 25.2 |

At 100k the sweep beat the modules in 9/9 rounds on both hosts. Sharing alone won 8/9 native and 5/9 Wasm. Median absolute deviations for modules, sharing and sweep were 53, 52 and 69 ms native, 72, 100 and 73 ms in Wasm. An earlier seven-round comparison with Room first throughout suggested 12% and 13%. I found no reliable crossover for sharing alone.

At 100k, batching the separate plans saved 20% native and 10% in Wasm, winning 8/9 and 6/9. At 10k native it saved nothing. With the nearest point computed once, sharing actually cost 69 ms on the large Wasm map. Measure the cheap repair first.

At 1,024 posts the joint sweep saved 4.4 and 4.7 ms. At 2,048 it saved 10.5 and 11.2. In an earlier run 2,048 saved only 7.4 ms natively. Both cleared 10 ms at 4,096. Treat those as sizes to measure again on a different park.

</details>

<details>
<summary>How to decide, and the full park count</summary>

**Compile one.** At [type checking](../compiler/src/check.rs), recognise only resolved operations. Keep a small private record of subject or link occurrence, lines, ordered reads, guards, measurements, units and input slots. For Room the record says to start at each post, search frames to 2.1 m, skip its own, measure to each nearest point and emit by frame. The judge supplies `min_room_mm`, including overrides.

Accept independent calls with fixed reads and choices, plus one ordered count, extremum, first return or emission loop. Require known helper effects and prove indices and allocations safe, including the first corner. Any doubt leaves the original module in charge.

Rust stays on rustc. A module can hide state, as [post_keeps](../tests/park/rules/post_keeps.rs) does. All three can reuse engine answers. Keep normal Python for breakpoints.

**Match several at load.** Require the same revision, origin, plane, kinds, arguments, direction and order. A smaller radius works only for an exact prefix, ties by id. Check each caller's reach. Recreate handles, replay that reader's touches and remember the ground searched even on a miss. Cap storage. At run time use actual affected rows and fan-out to decide whether either saving pays.

**Keep the meaning.** Variable link counts are fine. Offsets into a flat list preserve order and duplicates. A mask turns off each row at its own return or first hit. Never evaluate a skipped divide or let a later bad link spoil the winner. Keep null, nothing measured and a gap with its first cause distinct. Stage each subject’s names, readings, targets and places until success. A late gap cancels earlier emissions. Finish each call before switching rules. The [judge](../engine/src/judge.rs) keeps comparisons, exceptions and keys.

A checked divide can fail on one row. A panic or overflow can stop the whole rule. Preserve language order and rounding (`round(2.5)` gives 2, `Math.round(2.5)` gives 3). If arithmetic could disagree with the source, refuse the shortcut. Bound memory and steps per call and in aggregate. Charge original work in original order. An unbounded walk, hidden state or a missing proof sends **the whole rule** back to its module before anything is published. Discard speculative results and read logs together.

Today imports already give `reads`. Bound reach by maximum origin displacement plus radius across settings. [Pieces](../contract.md#checked-pieces) add 1 mm, links from candidates and evidence behind reverse links. Keep runtime guards where no bound follows. A linked pit could be anywhere.

| [Park](../tests/park/rules) by file stem | Rules | Examples | Verdict |
|---|---:|---:|---|
| `net_tested`, `pit_size`, `post_near`, `chute_ends`, `chute_grade`, `chute_run`, `chute_shade` | 7 | 47 | Fixed with guards |
| `chute_steep`, `pit_sides`, `post_load`, `post_clear`, `post_room` | 5 | 19 | One ordered loop |
| `chute_enters` | 1 | 8 | Change assignment and break to guarded first element |
| `chute_drops`, `post_rope`, `slide_total`, `post_passage`, `slide_late`, `slide_gap` | 6 | 24 | Keep scalar for opaque measurements, budgeted walks, mutation or nesting |
| `post_counts`, `post_doubles`, `post_fills`, `post_keeps`, `post_stops`, `slide_early` | 6 | 7 | Never shortcut these fuel, overflow, memory, state, trap and build refusal tests |

Manual screen of 61 files. Count each stem once by [folder preference](../loxodrome/src/loxodrome/rules/build.py), Python then Rust then TypeScript, including one unbuildable example. The guarded edit passed all eight Python examples. Both translations already take the first crossing directly. Outside that count the rule in `example/` (7 examples) and both survey checks (4) also fit the fixed group. Only the two post plans ran.

`post_load`, `post_rope` and `post_passage` can share the ordered `post.carries` list before their walks diverge. `chute_ends`, `chute_grade` and `chute_run` can share exit height where their guards overlap.
</details>

<details>
<summary>Five possible notes from <code>lox try</code> and a silence</summary>

Use a representative map and the author’s source line, sampled for Rust. Offer one readable change only after checking the whole answer, saving both 10 ms and 10% and passing [the profiler's test](../profile/src/compare.rs) every turn. Count a shared gain once per folder. These are mock messages for qualifying runs. Our cache trials would stay quiet.

```text
post_clear.py:18  You ask near(Frame, post, meters(2)) 100,000 times.
  Run with post.room and let it search first. Save 100,000 searches.

post_clear.ts:21  distanceTo finds the same point as nearest.
  Use const foot = frame.nearest(place) and return
  { value: place.distanceTo(foot), at: foot }. Save 70,000 nearest-point calculations.

post_room.ts:18  Put if (frame.linksTo(Frame.posts, post)) continue
  before nearest. Skip 10,000 frames these posts carry.

chute_run.rs:14  chute.ends and chute.grade also ask for height_at(chute.end()).
  Run them together to save two reads each time all three ask.

chute_enters.py:18  You use only the first crossing. Keep line 17.
  Try hits = crossings(chute, pit) and, if len(hits) > 0, take hits[0].
  On this map 391 batches could replace 100,000 calls.
```

The third imagines two lines reversed. Today's filter already comes first. Suppress it if reordering could hide a fault or change a stop. For `net_tested.py` on its eight examples, say nothing about speed.
</details>

<details>
<summary>Where the time goes today, in milliseconds</summary>

Eight warm saves of `post_clear`, alternating 299 and 300 mm, 16 posts plus 16 slides. Time from closing the file to exit of `make -s try rule=tests/park/rules/post_clear.py map=… json=1` and its equivalents, dependencies ready, sync off. Timers around [the build steps](../loxodrome/src/loxodrome/rules/build.py). Separate medians leave command startup, schema work and other overhead.

| File | Save to verdict | Build park measurements | Check and build rule | Native try including examples |
|---|---:|---:|---:|---:|
| Python | 1,018 | 303 | 314 | 225 |
| TypeScript | 2,219 | 298 | 1,542 | 207 |
| Rust | 9,509 | 273 | 8,676 | 336 |

The Python compiler call inside that 314 took **2.5 ms**. In six separate rebuilds, Node checked and read TypeScript in 438 ms. The compiler alone took 8.8 ms on a ready tree. The Rust Wasm build took 7,107 ms. Keep checks warm before rewriting the compiler. The page timings start with modules ready and exclude painting.

**100,000 rows** this time, half posts. On native, opening took 642 ms and building the tree another 36. Module load includes Wasmtime compilation. Restart uses an empty selection. Full runs include restart and reporting on the indexed map.

| Source | Load | Restart | Full | Crossings ≈ | Two searches | Measure |
|---|---:|---:|---:|---:|---:|---:|
| Python | 16 | .054 | 235 | 11 | 84 | 30 |
| TypeScript | 15 | .052 | 203 | 11 | 74 | 26 |
| Rust | 141 | .073 | 192 | 10 | 70 | 26 |

Seven runs after warm-up. Time inside `near_place` and `near_thing` includes their geometry. Explicit measurement is `line_nearest` plus `place_distance`. I timed these separately and subtracted timer overhead. A million calls put a fuel-charged import about 10 ns above local arithmetic and guest entry near 35 ns. Multiply by 885,000 imports (Rust 825,000) and 50,000 entries. Different signatures cost differently. The rest includes loop work, other engine calls, fuel, comparisons and reports. The Python module found the nearest point 70,000 times for 35,000 measurements. Removing the duplicate targets roughly 6% of this run.
</details>

## 2 · What earns its keep

| Dream | What we get | Cost | Needs first | Call |
|---|---|---|---|---|
| Draw a missing example | Catch a millimetre | Generate and shrink | Literal and real judge | Yes |
| Explain a pass | Checkable decisions | Replay one call | Lines and actual limits | Yes |
| Offer a mended line | Less repeated work | Test the edit | A measured delay | Yes |
| Share a search | Fewer tree walks | Retain ordered hits | Wins after repairs | Later |
| Sweep columns | Faster full maps | Another evaluator | Exact stops and reads | Later |
| Use wide instructions | Parallel arithmetic | Masks and tails | A hot numeric loop | Later |
| Infer reach, horizon and reads | Smaller pieces | Bound all paths | Known helper effects | Later |
| Show searched ground | Explain empty results | Track misses | One trace | Later |
| Recheck by field | Fewer calls per edit | Finer dependencies | Cheaper indexing | Later |
| Describe an edit | A sentence and a witness | Run both versions | Tiny examples | Later |
| Smallest park per branch | Total coverage | Search explosion | Finite domain | No |
| Prove translations agree | Less duplicate review | Model geometry | Exact semantics | No |
| Sign a prose rule | Review without code | Hidden exceptions | Faithful translation | No |
| Save to map under 100 ms in-page | Instant colour | Port toolchains | Browser budget | No |
| One path for all three | One optimiser | Model arbitrary state | Restrict Rust | No |

### The case for standing still

A Python breakpoint on line 18 works today. Our [random tests](../tests/test_example.py#L197) compare 300 edits with fresh runs. The [engine](../engine/src/judge/reuse.rs) can already replay readings when a limit changes. Mend duplicate calls. Run both source and modules on random parks, especially at the edges. A second evaluator must learn exactly when to forget a finding.

**Experiment 2.** I changed [300 mm](../tests/park/rules/post_clear.py#L16) to 299. All three examples passed. So did 256 comparisons on uniform random parks. Five probes around the literal caught it twice. Two posts **299.5 mm apart** suffice. Remove either and the difference disappears.

<details>
<summary>Experiment 2 · The example to put up for review</summary>

Today's [try](wiki/Debug-a-rule.md) varies declared limits. This number is in the rule body. I took it from the Python tree, picked the two-post shape and moved Q east at the equator. I used `rng = random.Random(42)` and drew 256 nanodegree offsets with `rng.randrange(44917)`. Missing a millimetre in five metres is about 95% likely in that many draws.

Snap −1, −½, 0, ½ and 1 mm from the literal to the grid. The offsets were 2686, 2690, 2695, 2699 and 2704. The first two changed both posts’ answers. The three original modules agreed with interpreted Python on all 261 maps. The edited Python module agreed with the edited source. The generated example passed the original and failed the edit at all four test locations.

```python
Example(
    "Half a millimeter inside",
    [draw(Post, "P", [(0, 0)]), draw(Post, "Q", [(0.2995, 0)])],
    fails("P", mm(0), at=(0, 0)),
    fails("Q", mm(0), at=(0.2995, 0)),
)
```

Both posts see a neighbour within 300 mm, so line 17 returns zero. Check that reasoning by hand before accepting the example. Agreement alone could preserve a shared bug.
</details>

<details>
<summary>What travels well from other compilers</summary>

[Umbra](https://umbra-db.com/) can start a query cheaply and specialise hot work as it runs. Compiling a tight loop pays on a million posts. On four, compilation can cost the whole visit. [DuckDB](https://duckdb.org/docs/stable/internals/vector) uses selection vectors. [DataFusion](https://docs.rs/datafusion/56.0.0/datafusion/) plans over Arrow batches. Borrow their way of picking live rows. One validity bit would conflate an explicit null with a missing observation.

[Soufflé](https://souffle-lang.github.io/) chooses indexes for joins. Set semantics would lose a repeated link. [Differential Dataflow](https://docs.rs/differential-dataflow/0.26.1/differential_dataflow/trace/) keeps indexed histories and [DBSP](https://docs.rs/dbsp/0.401.0/dbsp/) derives updates through operators. Deleting the closest frame reveals the runner-up. Keeping that state everywhere costs memory even on maps judged once. Borrow [Salsa](https://docs.rs/salsa/0.29.0/salsa/)'s trick in rust-analyzer of stopping when a recomputed answer is equal. A newly arrived frame must still invalidate an empty search.

[Halide](https://halide-lang.org/) separates what to compute from how to schedule it. Keep the schedule private. [MLIR](https://mlir.llvm.org/) retains domain operations until lowering, but each dialect and pass adds upkeep. [Cranelift](https://cranelift.dev/) already serves Wasmtime here, too late to recover why a frame was skipped. [SQLite](https://sqlite.org/opcode.html) makes a case for one inspectable bytecode. We have Wasm.

Use intervals from [abstract interpretation](https://www.di.ens.fr/~cousot/COUSOTpapers/POPL77.shtml) for conservative bounds. An unknown helper can erase the gain. An [SMT solver](https://microsoft.github.io/z3guide/) could suggest a witness for a small branch. Replay it on the real grid. Unsatisfiable inside a box says nothing outside it.
</details>

**First step.** Add the 299.5 mm example to `post_clear.py`. Bias random tests towards literals, shrink disagreements and offer examples for review. Trace one real call and its comparisons on demand. Suggest a fix only after timing it.

**Stop before a second evaluator.** Try sharing in the engine first. Require a bounded cache to beat repaired modules by both 10 ms and 10% on representative parks in both hosts, with no reversals. Require the same again for columns over sharing. Veto any shortcut that changes a verdict, read, profile result or budget stop, needs a new rule language or takes more than one person to understand.
