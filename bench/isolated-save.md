# Saving one rule in a private build

## Rust watch and the ordinary judge

The median build on a small Rust save took 1.32 seconds longer than
at `2dcafbb`.
Judging the heavy rule took 13.5 ms less at the median. The 100,000-row
judgement improved at the median and got slower at p95.

Watch and judge both build the Wasm guest with the workspace
[`rule` profile](../Cargo.toml). Watch keeps its verified tools,
dependencies and native incremental target. On a body edit it still
rebuilds the guest. The ordinary [Make recipe](../Makefile) now requests
only a `cdylib` for Wasm. When it also requested an `rlib`, the pinned
Cargo omitted fat LTO even with `--profile rule`. The guest rustc
invocation now contains `-C lto=fat -C codegen-units=1` and
`-C overflow-checks=on`.

Both builds trim file paths and finish without line tables. The native
declaration needs the workspace's JSON features to keep the same key
order. A [compiler wrapper](../rust/guest-rustc.sh) gives the generated
`kinds.rs` a stable path in panic locations. Otherwise it embeds a hash
of the build script, which differs between the private and ordinary
workspaces. The [parity test](../tests/test_watch_rust_inputs.py)
compares complete Wasm bytes for both rules below.

### Saving a Rust rule on 32 rows

The timing cells give **median / nearest-rank p95 in milliseconds**.
The test makes 31 edits of [post.clear](../tests/park/rules/post_clear.rs)
in each watch, first `2dcafbb` and then `8eac13b` with the changes from
main through `c6f2d26`. Each edit replaces one search radius so two findings
alternate between new and gone. The table excludes the first answer,
which builds the dependencies. The old guest used 16 code generation
units, no LTO and line tables. Both builds checked overflow.

| Clock | Old watch | Workspace `rule` |
| --- | ---: | ---: |
| Build | 1,095.0 / 1,763.1 | 2,416.9 / 4,091.0 |
| Judge 16 posts | 0.249 / 4.073 | 0.206 / 1.397 |
| Entire terminal save | 1,431.5 / 1,973.5 | 2,575.6 / 4,263.9 |

The build clock covers `Compiler.build`, from checking inputs through
the native declaration, compiling and finishing the Wasm, and reading
back the module. The judging clock covers only `WatchRule.judge`. The
terminal clock runs from atomic replacement through the final byte,
including detection, Wasmtime setup, examples, map handling, comparison
and printing. The 31 terminal answers matched across revisions. The
driver compared each answer with the expected text from fresh runs.

The single cold build in each live watch took 9.01 s before and 14.84 s
after. Judging the first 16 posts took 0.337 and 0.274 ms respectively.
One start per version cannot establish a cold median or tail.

### Judging with prebuilt Rust modules

The driver runs both sets of guests on the **same** new native host.
It opens one map per workload and runs each guest once before timing to
populate indexes. For 101 pairs it alternates which guest goes first.
The clock covers `WatchRule.judge` alone, including map validation,
the Wasm calls, report assembly and JSON encoding. No building, Wasmtime compilation, examples,
file input, map loading or terminal output is on this clock. Both guests
must run every subject every turn. The driver checks each module digest
against the Wasm bytes that ran. All other report bytes must match
across builds.

| Judging alone | Calls | Findings | Old watch ms | Workspace `rule` ms |
| --- | ---: | ---: | ---: | ---: |
| `post.clear`, 100,000 rows | 50,000 | 4,999 | 236.1 / 309.8 | 227.5 / 350.0 |
| `chute.steep`, 262,144 stretches | 2,048 | 256 | 130.5 / 185.4 | 117.0 / 158.0 |

The first map has 50,000 posts and 50,000 slides. The heavy rule,
[chute.steep](../tests/park/rules/chute_steep.rs), reads both heights
and computes a distance and rounded gradient on every stretch of 2,048
chutes with 129 surveyed positions each. One in eight has a steep
stretch in the middle. All 202 timed pairs agreed apart from the expected
module digest.

The `rule` guest judged faster in 61 of 101 pairs on the large map and
70 of 101 pairs on the heavy rule. The large map p95 rose by 40.2 ms.
These two cases on a shared machine do not establish a general speedup.
The comparison changes the guest build as a whole, including code
generation units and line tables. It cannot isolate the cost of LTO.

### Reproduce the Rust profile comparison

Linux 6.18.64 x86-64, AMD EPYC 9V74, four CPUs by quota, 16 GiB,
Python 3.12.14 and Rust nightly-2026-12-26. No other test suite ran
during timing. Use separate checkouts of the two commits with their own
installed extensions. Copy [rust_profile.py](rust_profile.py) to
`bench/` in both checkouts. Set `runs` to the same absolute output
directory outside both trees. Run this first with `side=before` in the
old tree and then with `side=after` in the new tree.

```sh
export CARGO_BUILD_JOBS=4
unset CARGO_PROFILE_RELEASE_LTO
CARGO_PROFILE_RELEASE_LTO=false uv sync --locked --reinstall-package loxodrome
make measures
mkdir -p "$runs/$side"
.venv/bin/python bench/rust_profile.py --save "$runs/$side" --turns 31 > "$runs/$side/terminal.jsonl"
.venv/bin/python bench/instant.py --table < "$runs/$side/terminal.jsonl"
```

The release override above applies only to building the Python host.
The driver records the cold build and judgement first in `stages.json`,
then the 31 edits. It keeps both original Wasm guests. Run this in the
new tree for the separate judging clocks.

```sh
.venv/bin/python bench/rust_profile.py --judge "$runs/before" "$runs/after" --turns 101 > "$runs/judge.jsonl"
.venv/bin/python -m tests.test_watch_rust_inputs
```

## A thousand TypeScript saves

The engine kept an empty slot the size of a whole map or rule for
every handle it had closed. Each new edition opens a rule, applies its
settings and checks its examples on temporary maps. The live objects
went away but the two vectors kept growing. The same storage pattern
applied to measurement modules. [The handle table](../engine/src/handles.rs)
now keeps only live entries, with increasing numbers so an old handle
cannot reach a replacement. Closing an entry can move later pointers.
The watch normally holds only a few at once. Numbers do not wrap.
A thread can open 2³¹ maps over its lifetime. At that limit the map
number becomes −1. The long run did not exercise this limit.

The allocation stacks led to `Session::hold_map` during example checks
and `open_rule` during rule setup. Alternating two already compiled
TypeScript guests through the watcher reproduced the growth without
running Node. Anonymous memory went from 25,296 to 39,292 KiB between
turns 2 and 1,000. With the fix it read 21,032 KiB at both ends.
A regression test that holds one map and closes 100 others counted
101 slots before the fix and one afterwards.

### Resident memory after the terminal reply

The machine and tool versions are the same as for the mixed builds
below. Each column is one Linux watch of `post_clear.ts` on 32 rows. The
driver replaces the radius on every save and checks the complete reply
against the alternating two-finding messages from fresh runs. All
1,000 answers agreed in each run. The measurement sums resident pages
from `/proc/PID/stat` for the watcher and its children after the reply.
It counts shared pages per process and misses temporary compiler peaks.
Linux page counts are approximate and can fall under memory pressure.

| Save | Before, `62ba68f` MiB | After, `749453b` MiB |
| ---: | ---: | ---: |
| Startup | 62.09 | 61.92 |
| 100 | 63.84 | 61.92 |
| 200 | 64.86 | 62.48 |
| 300 | 66.24 | 61.36 |
| 500 | 68.61 | 61.36 |
| 750 | 71.49 | 61.40 |
| 1,000 | 73.85 | 61.20 |
| Saves 1–1,000, median / p95 | 68.61 / 73.72 | 61.40 / 62.48 |
| Saves 501–1,000, median / p95 | 71.49 / 73.86 | 61.40 / 61.40 |

The watch process itself went from 40.70 to 53.07 MiB before and
40.57 to 40.48 MiB after. An additional 1,000 saves at `943078d`
went from 61.90 to 61.66 MiB for the process tree. This establishes
the behaviour for one workload. A project that keeps importing new
paths can still grow its set of file subscriptions.

The synchronous TypeScript API also let Node exit before collecting
the checker. Those exited processes have zero RSS. A Linux child
subreaper around the driver collected 1,006 orphans before the fix
and zero in either fixed run, including startup and reference commands.
The [checker test](../tests/test_watch_typescript.py) observes child
starts and exits on both good and broken saves. TypeScript still checks
and executes the declaration afresh on every save.

The runs shared the four CPUs with other builds and tests, with
different levels of contention. Median / nearest-rank p95 terminal
times rose from 1,934 / 5,442 ms to 2,774 / 6,568 ms in those runs.
Use them only as observations under load. For the same memory probe
on the earlier revision, copy [instant_terminal.py](instant_terminal.py)
from this checkout into its bench folder. The early run used the same
`instant.rss` call from a separate observer.

```sh
.venv/bin/python bench/instant_terminal.py --languages ts --rows 32 --turns 1000 --memory
```

### Isolated saves and judging after the storage change

The timing runs below had no competing test suite. Times are median /
nearest-rank p95 in milliseconds. Each session changes the radius
31 times on the 32-row park. Use the Rust profile command above. For
TypeScript terminal times use `--turns 31` and omit `--memory` in the
preceding command. The TypeScript probe
wraps the same two calls as the Rust probe, with `post_clear.ts` as
input. Exclude startup, including the first check that subscribes to
newly discovered files. Every expected terminal message matched.

| Workload | Clock | `2dcafbb` | `749453b` |
| --- | --- | ---: | ---: |
| TypeScript, 62 saves | Build | 786.2 / 1,847.5 | 809.7 / 1,216.8 |
| | Judge | 0.224 / 1.158 | 0.235 / 1.883 |
| | Terminal | 838.1 / 1,900.3 | 888.2 / 1,288.5 |
| Rust, 31 saves | Build | 1,364.4 / 2,009.2 | 2,173.0 / 3,514.6 |
| | Judge | 0.296 / 0.992 | 0.287 / 0.740 |
| | Terminal | 1,565.4 / 2,208.1 | 2,341.2 / 3,668.0 |

The TypeScript build medians were 588 then 782 ms when the old watch
ran first, and 845 then 1,041 ms when the new watch ran first. The
combined median rose and p95 fell. The variation between sessions
makes it hard to attribute either change to waiting for the checker
to exit.

The optimized Rust watch ran first. Its median build took 809 ms more.
Its two guest files matched ordinary builds byte for byte. Both sets
of guests also matched the ones from the earlier profile experiment.
Replaying them on the `749453b` host with the same 101 alternating
pairs per workload gave these judging-only times.

| Judging alone | Old watch ms | Workspace `rule` ms |
| --- | ---: | ---: |
| `post.clear`, 100,000 rows | 251.4 / 440.7 | 226.8 / 336.6 |
| `chute.steep`, 262,144 stretches | 140.3 / 210.3 | 114.7 / 161.1 |

All 202 timed pairs agreed apart from the module digest. The large-map
p95 went in the opposite direction in the earlier run. The median
improved in both runs. On the same code,
`.venv/bin/python -m tests.test_watch_edits` matched fresh verdicts
for all 3,000 randomized Python saves. Of the map moves, 422 needed only a partial judgement.

## Mixed builds with the ordinary judge

All 18 runs finished. Even the first run on main took 248 seconds
end to end. The cold build on `2dcafbb` took 27 seconds longer than
main, then its warm builds were faster at the median. These runs show
how a timeout can occur on either revision. They cannot identify the
cause of a particular timeout without its deadline, target contents
and load.

The machine ran Linux 6.18.64 x86-64 on an AMD EPYC 9V74 with a
four-CPU quota and 16 GiB. Tools were Python 3.12.14, Rust
nightly-2026-12-26, Node 24.22.3 and TypeScript 7.1.2. Each revision
had its own installed extension, locked packages and initially empty
target. The three checkouts ran in table order with no other test
suite running. In each, run the command once cold and then five more
times on the same target.

```sh
export CARGO_BUILD_JOBS=4
unset CARGO_PROFILE_RELEASE_LTO
.venv/bin/lox judge --make tests/park --map tests/park/results.json --json
```

Seconds, one cold observation and warm median / nearest-rank p95.
With five repeats p95 is the maximum. The build clock starts at
`build.run` and stops at the call to `core.command("judge", …)`. It
includes validation, the measurement module and all rule builds. The
judge command clock includes Wasmtime setup, examples, loading the
map, judging and writing JSON. See the prebuilt guest comparison above
for judging alone. The total clock also includes starting and exiting
the CLI. Each column is summarised separately.

| Revision | Cold build | Cold judge command | Warm build | Warm judge command | Warm total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Main `c6f2d26` | 238.29 | 8.14 | 59.15 / 63.05 | 8.64 / 10.00 | 68.17 / 72.03 |
| `2dcafbb` | 265.05 | 7.53 | 48.67 / 59.11 | 8.32 / 9.82 | 57.27 / 69.38 |
| `749453b` | 226.60 | 8.41 | 15.75 / 20.23 | 7.81 / 10.57 | 24.39 / 31.50 |

The three Rust recipes alone took 50.15, 41.45 and 9.21 seconds at
the warm median. The new recipe emits just the guest and uses fat LTO.
The warm judge command had the slowest p95 on the last revision.

The park has 32 Python sources, three Rust and three TypeScript.
It deliberately stops four rules, including a rejected TypeScript
declaration. Each command returned status 1 with 37 module records,
37 findings and the four stops. Repeats within each revision gave
identical JSON bytes. Against main, blanking just the `module` digests
left identical reports. Five module digests changed at `2dcafbb`,
and the three Rust digests changed as well at `749453b`.

### When a Rust build crosses another save

A change during a build can make the wait span two compilations.
The watch lets the first build finish, discards it if the inputs changed
and starts the next. The measurements below reproduce a wait longer
than 260 seconds. They do not show that any one compiler invocation
took that long.

Run `lox watch tests/park/rules/post_clear.rs --map park.json --json`
on the same 32 rows. Start with the ordinary rule and save three
changes to its radius. For a fourth edit, replace `mm(300.0)` with
`mm(if include_str!("../radius.txt") == "wide" { 300.3 } else { 300.0 })`.
Start with `wide` in `tests/park/radius.txt`. Two seconds after
`Compiler.build` starts, atomically replace just the text with `near`.
Wait for the reply, then replace just the text with `wide` again.
The two nearby posts enter and leave the findings together.
All 12 published JSON lines across the two revisions matched separate
`--once` runs byte for byte, including the call counts and module digests.

| One sequence per revision | `2dcafbb` | `749453b` |
| --- | ---: | ---: |
| Superseded build, s | 141.74 | 106.73 |
| Replacement build, s | 151.41 | 112.41 |
| Replacement judge, ms | 0.337 | 0.182 |
| Fourth edit through final reply, s | 293.43 | 219.32 |
| Next text-only build, s | 159.76 | 98.27 |
| Next text-only judge, ms | 0.340 | 2.741 |
| All three full builds, median / p95 s | 151.41 / 159.76 | 106.73 / 112.41 |
| Both published judgements, median / p95 ms | 0.339 / 0.340 | 1.461 / 2.741 |

The build and judge clocks are the ones in the 32-row profile test.
The discarded build never reached the judge. With so few observations
the p95s are just the maxima. The watch reported `unverified include`
and used a fresh Cargo target for every build of the rule with this
text input. Ordinary verified source edits still share dependencies.
The fallback and the wait for a superseded build belong to watch.
Machine speed and load determine how long that work takes. The trace
cannot identify a previous slow save without its input and build log.

## Earlier private builds through `2dcafbb`

The following tables predate the return to the workspace `rule` profile.
They measure complete saves, including both building and judging.
On 32 rows the median terminal answer took 114 ms in Python, 562 ms in
TypeScript and 1.35 seconds in Rust. Python met its median
goal. TypeScript still runs a full check and declaration on every save.
On the paired map test only Python improved at the median. The p95
rose in all three languages.

The measurements use the park clearance rule in
[Python](../tests/park/rules/post_clear.py),
[TypeScript](../tests/park/rules/post_clear.ts) and
[Rust](../tests/park/rules/post_clear.rs).
Timing cells show **median / nearest-rank p95** in
milliseconds unless marked MiB. With seven observations the p95 is
the maximum. Single observations have no p95. The clock runs from
atomic replacement to the last byte of the complete answer, including
noticing the save, building, examples, indexing, judging and writing.
Cold timing starts at process launch.

## What the terminal shows

The baseline here is the full rebuild at `8e5b637`. The changes to
the radius alternate two findings on every save. There is no memory
sampler in this test. The final column counts new saves within the goal.

| Rule | Rows | Saves before / after | Before ms | After ms | Goal ms | Within goal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Python | 32 | 101 / 101 | 699.3 / 1,081.0 | 113.5 / 201.6 | 150 | 82 |
| Python | 100,000 | 101 / 101 | 1,018.4 / 1,471.6 | 391.1 / 662.6 | — | — |
| TypeScript | 32 | 51 / 51 | 1,179.0 / 1,946.5 | 562.1 / 840.9 | 350 | 0 |
| Rust | 32 | 7 / 51 | 97,316.3 / 111,868.6 | 1,354.3 / 2,531.5 | — | — |

Only 17 of 101 small Python replies arrived within 100 ms. The
100,000-row Python rule still runs on all 50,000 posts when the body
changes. The paired map test below changes rows with the rule unchanged.

## A 1% edit against the version before the fix

[Alternate the two watches](instant_maps.py), reversing their order each
turn. Both stay open. Move the same 1,000 slides out of 100,000 rows
on each of 21 turns per language. This includes reading the complete
JSON snapshot and updating the index. No memory sampler runs. Time the
two answers separately, then run a fresh command outside both clocks.

| Language | Before the fix at `2a1f1fd` ms | Now ms | Calls per edit now |
| --- | ---: | ---: | ---: |
| Python | 600.8 / 898.5 | 556.4 / 1,087.7 | 1,000 |
| TypeScript | 472.1 / 848.4 | 1,197.4 / 2,030.6 | 1,000 |
| Rust | 530.8 / 655.4 | 652.8 / 1,308.5 | 50,000 |

All 63 current map edits and three initial answers matched the fresh
command. Only `calls` may differ. The older Rust profile also has a
different module digest. All its other report bytes matched. An
individual run can give a different ranking. For example, seven
sequential Rust edits at `2a1f1fd` took 755 / 1,073 ms with memory
sampling. Use the paired table to assess the map goal.

## Full rebuild versus private build

The before column returns to `8e5b637`. These JSON runs include a
resident memory sampler. Each language has cold starts and rule edits at
both sizes, plus 1% edits to the large map.

| Language | Rows | Change | N each | Before ms | Now ms | Before MiB | Now MiB |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Python | 32 | cold | 21 | 1,712.5 / 2,690.1 | 1,693.4 / 2,785.1 | 47.6 / 47.8 | 93.1 / 94.4 |
| Python | 32 | rule | 21 | 867.3 / 1,275.1 | 99.7 / 230.8 | 62.3 / 62.5 | 102.5 / 103.5 |
| Python | 100,000 | cold | 21 | 2,810.2 / 4,684.8 | 2,538.8 / 3,702.7 | 256.6 / 257.2 | 292.3 / 292.5 |
| Python | 100,000 | rule | 21 | 1,124.8 / 1,825.5 | 388.1 / 602.7 | 288.8 / 289.1 | 319.2 / 319.9 |
| Python | 100,000 | map | 21 | 1,334.2 / 2,594.0 | 462.9 / 627.7 | 286.5 / 286.7 | 303.8 / 303.8 |
| TypeScript | 32 | cold | 7 | 4,212.9 / 4,541.7 | 2,968.0 / 6,690.7 | 177.2 / 179.2 | 203.2 / 206.3 |
| TypeScript | 32 | rule | 7 | 1,295.8 / 1,769.1 | 838.8 / 1,333.0 | 188.1 / 192.0 | 215.2 / 216.7 |
| TypeScript | 100,000 | cold | 7 | 5,590.3 / 6,145.2 | 4,610.8 / 5,452.5 | 256.6 / 257.5 | 277.8 / 278.1 |
| TypeScript | 100,000 | rule | 7 | 1,439.1 / 2,316.0 | 971.1 / 1,703.5 | 416.1 / 416.8 | 433.8 / 436.0 |
| TypeScript | 100,000 | map | 7 | 1,576.7 / 4,892.1 | 1,182.0 / 1,426.8 | 414.1 / 417.1 | 435.5 / 438.7 |
| Rust | 32 | cold | 1 | 113,842.8 | 8,913.6 | 957.7 | 1,029.0 |
| Rust | 32 | rule | 7 | 117,195.7 / 140,541.1 | 1,583.0 / 2,442.9 | 973.5 / 1,004.8 | 401.2 / 406.8 |
| Rust | 100,000 | cold | 1 | 100,075.6 | 12,501.7 | 934.2 | 962.9 |
| Rust | 100,000 | rule | 7 | 104,600.9 / 113,300.2 | 2,233.0 / 2,474.3 | 1,141.5 / 1,179.0 | 566.5 / 572.0 |
| Rust | 100,000 | map | 7 | 109,571.7 / 120,923.4 | 935.5 / 1,561.8 | 1,149.0 / 1,170.5 | 231.0 / 232.6 |

The Rust map p95 fell from 1,170.5 to 232.6 MiB. The corresponding
`2a1f1fd` result here was 202.8 MiB, so the new peak was 1.15 times
that value. Each watch holds at most one Rust workspace. The first
Rust build used more memory in both sizes. Small Python saves exceeded
the 1.5× memory budget at p95. A separate compiler and its short-lived
child share pages, which the sum counts twice. Python and TypeScript
cold medians fell, but both small-map cold p95s grew. Seven TypeScript
starts and one Rust start per size do not establish a reliable tail.

The sampler follows the watcher and its descendants via Linux procfs,
waiting 10 ms between samples. Each reported memory number summarizes
per-turn peaks. Very short peaks can escape the sampler. The first
sampler scanned the status of every process and missed short turns.
The table uses reruns of those series with [the revised driver](instant.py),
which skips processes present before launch. A separate Python run
without sampling took the following times.

| Python JSON | N each | Before ms | Now ms |
| --- | ---: | ---: | ---: |
| 32 rows, rule | 21 | 648.3 / 1,075.0 | 79.5 / 109.6 |
| 100,000 rows, rule | 21 | 1,059.2 / 2,029.9 | 448.5 / 653.2 |
| 100,000 rows, map | 21 | 1,405.7 / 1,761.1 | 565.6 / 675.3 |

All 202 Python terminal replies, 51 TypeScript terminal replies, the
first seven Rust terminal replies, 65 unsampled JSON replies, 105
sampled Python replies and 35 sampled TypeScript replies agreed between
the two revisions. All 23 Rust JSON comparisons differed only in the
module digest. The new Rust build also matched independent empty targets
on all 23 replies **with the module digest included**.

The next measurement should separate TypeScript project creation from
declaration execution and isolate the cost of rebuilding the spatial
index. A change to either path needs the same fresh comparisons.

## What survives a save

Run `uv run --locked lox watch tests/park/rules/post_clear.py --map tests/park/results.json`
from the checkout. The first answer includes examples. Change the search
radius, save and read the key changes. Use the corresponding `.ts` or
`.rs` file for the other compilers. The [watch guide](../docs/watch.md)
describes the reasons printed on standard error.

* A simple Python declaration imports the public constructors and the
  project's generated kinds. The watcher checks the declaration syntax
  and import search paths before staging the exact bytes. It hashes
  names and contents, including the schema, generated kinds, settings,
  budget, words and measurement Wasm. The identity also covers the loaded
  compiler, interpreter and extension. One successful module can survive
  an unchanged build. Changed inputs run in a disposable fork of a clean
  compiler process. An imported helper or executable top-level expression,
  including an outside read, takes a fresh interpreter with empty bytecode
  storage. The fork template never imports a rule.
* TypeScript starts the checker and declaration process together. The
  latter waits for the check before executing the declaration. Both
  processes start afresh even on map saves. A successful type check
  cannot establish which files the declaration can read. Only the
  Python tools that stage the project stay warm.
* A standard Rust crate gets one private offline workspace. The installed
  schema compiler prints its kinds. The workspace holds the rule SDK,
  checked package archives from the lockfile and the crate's sources.
  A changed Rust body invalidates the native and guest completion markers.
  Cargo uses content fingerprints and rustc reports nested input paths.
  Only the native compilation is incremental. It builds an rlib without
  linking an unused shared library. Its library and the fully recompiled
  guest must report matching paths, file lengths and BLAKE3 checksums.
  The fixed declaration entry point may have no extra dependencies.
  New files, a new schema or a changed workspace replace the target.
  An unchanged crate keeps a verified pair of binaries. The native
  declaration runs again and the schema library finishes the guest
  with current settings on every turn. No Rust readings carry across
  map edits. The timings above used Wasm with overflow checks, line
  tables, 16 code generation units and link-time optimization off.
  Rust watch now uses the same `rule` profile and finisher as `judge`.
* The installed tools are trusted. Replacement of a loaded compiler,
  interpreter or guarded tool, including through an observed link, can
  require restarting the watch. A custom generator, modified SDK or
  unverified input takes the full Rust build. The stock SDK fingerprint
  intentionally covers the generator sources, workspace profiles,
  toolchain file and lock. Changes there need a new review before
  updating the fingerprint in [watch_rust.py](../loxodrome/src/loxodrome/rules/watch_rust.py).

The [full Rust breakdown](watch_rust_cost.md) measures the regression.
Three instrumented saves at `8e5b637` took 88.2 / 92.7 seconds. Compiling
tools and dependencies accounted for 72.8 / 76.6 seconds. The native
declaration, guest and schema finisher launched Cargo separately on each
empty target. The earlier uninstrumented 67.5-second median was on
`19c0434`. The parallel native and guest builds borrow from `b91d4c7`.
That branch's preview and timestamp rules do not select a result here.

## What the comparisons cover

Run the following from the root after preparing the checkout below.

```sh
.venv/bin/python -m pytest -q tests/test_watch{,_build,_edits,_isolation,_typescript}.py
.venv/bin/python -m tests.test_watch_rust_inputs
.venv/bin/python -m tests.test_watch_edits
```

The live and fresh commands have separate histories. The drivers compare
the JSON bytes including module and source digests, settings, findings,
refusals and the diff. They omit only the per-turn work counter `calls`.
A fresh command rebuilds from scratch and indexes the whole map. The
ordinary terminal driver compares complete output against three fresh
messages covering the start and the two alternating transitions.

The six regressions cover a shifted clock, a nested Rust include, a
previously missing Python import, a retargeted rule, a private TypeScript
install and a commented inherited configuration. A separate review found
package shadowing, replacement through linked compiler files, startup hooks
and an edited Rust generator that read a file. These cases now force a
fresh build or a restart. The Rust driver compared six steps with empty
targets, changing both the included radius and the declaration version
in a separate include.
Independent probes also checked ten native and guest builds with backdated
edits and nine missing, malformed or inconsistent dependency reports.
The guard relies on the pinned compiler reporting its inputs correctly.

The final checks passed with `make library`, `make lint test`,
`make test-native`, `make test-package` and `make test-frozen`. The
profiler timing assertion `a_stop_keeps_the_time_of_the_maps_before`
failed once while the replay was running. It passed in isolation and
in the full rerun without other jobs. That rerun reported 599 Python
tests passed and 40 skipped. The assertion and frozen answers are unchanged.

The random replay uses seeds 42–45 on four Python rules, 750 saves each.
Two can use isolated builds and two exercise general imports. All 3,000
matched, with 422 moves judged in part. The counts include 70 same-second
rule replacements, 32 helper replacements, 32 outside edits, 33 link
retargets, 32 configuration edits, 32 package changes including installations
and removals, and 70 broken settings. The same seeds matched again
after tightening tool guards and again on the final implementation.
These are 3,000 distinct turns. Rust and TypeScript have targeted
comparisons.

Watch is for trusted code. Builds in a private directory retain normal
operating system permissions. Native extensions, arbitrary external
programs and network filesystems can change without a local event. Save again after
changing unobserved files and restart after changing the environment.
These runs cannot establish correctness for every program or write race.

## Reproduce the timing runs

Linux 6.18.64 x86-64 on an AMD EPYC 9V74, four CPUs by quota and
16 GiB of memory. Python 3.12.14, Node 24.22.3 and Rust
nightly-2026-12-26. The watches run on a shared machine. No other
test suite ran during the timed series. Performance varied across
the session. Use the sample counts above when comparing tails.

Use separate checkouts with their own installed extension. The old
build is `8e5b637`. The map comparison also needs `2a1f1fd`. The
new Rust implementation is `bab97c0`. Python and TypeScript ran on
`1d988d8`. The subsequent product change affected only the Rust compiler.
The paired map comparison uses the final implementation for all three.
Copy [instant.py](instant.py), [instant_terminal.py](instant_terminal.py)
and [instant_maps.py](instant_maps.py) from `eed56f5` into `bench/` in
each checkout before timing. Keep benchmark logs
outside the watched folders. These commands use Bash.

```sh
export CARGO_PROFILE_RELEASE_LTO=false CARGO_BUILD_JOBS=4
uv sync --locked
npm ci --no-audit --no-fund
make measures
mkdir -p target
```

Run the following on the full rebuild and the new version. In the
first two terminal commands the defaults are both sizes and 101 Python
saves, then 51 TypeScript saves on 32 rows. Set `rust_turns=7` on
the old version and `rust_turns=51` on the new. For Rust JSON, omit
`--verify` on the old version, which already builds a fresh target on
each save. For every other sampled series the driver launches the fresh
command between edits, outside the measured interval. The extra starts
complete the cold groups.

```sh
.venv/bin/python bench/instant_terminal.py > target/terminal.jsonl
.venv/bin/python bench/instant_terminal.py --languages ts --rows 32 --turns 51 > target/ts-terminal.jsonl
.venv/bin/python bench/instant_terminal.py --languages rs --rows 32 --turns "$rust_turns" > target/rs-terminal.jsonl
.venv/bin/python bench/instant.py --languages py --turns 21 --edits 21 --no-rss > target/pipe.jsonl
.venv/bin/python bench/instant.py --languages py --turns 21 --edits 21 --verify > target/py.jsonl
.venv/bin/python bench/instant.py --languages ts --turns 7 --edits 7 --verify > target/ts.jsonl
.venv/bin/python bench/instant.py --languages py --turns 0 --edits 0 --repeat 20 >> target/py.jsonl
.venv/bin/python bench/instant.py --languages ts --turns 0 --edits 0 --repeat 6 >> target/ts.jsonl
.venv/bin/python bench/instant.py --languages rs --turns 7 --edits 7 --verify > target/rs.jsonl
for series in terminal ts-terminal rs-terminal pipe py ts rs; do
    .venv/bin/python bench/instant.py --table < "target/$series.jsonl"
done
```

On the new revision, pass the path of the prepared `2a1f1fd`
checkout. Only the rows marked `early` and `current` time edits.
The two launches in each `start` group are different versions.

```sh
.venv/bin/python bench/instant_maps.py "$early_checkout" > target/paired.jsonl
.venv/bin/python bench/instant.py --table < target/paired.jsonl
```

For the separate sequential map runs on `2a1f1fd`, add
`--rows 100000` to the four JSON edit commands above and omit
`--verify` for Rust. See the [earlier runs](instant.md) for the
original phase tables and the cost of removing unsafe reuse.
