# Where a Rust save waits

Start with `compiler/instant-save` at `2a1f1fd` and the
[driver](rust_save.py) and [probes](instant_phases.py) here. Run in a trusted
Linux checkout. Keep the trace directory private. It contains local paths.
The driver copies the workspace and starts a real `lox watch --json` with
an empty private Cargo target for each rule.

```sh
export CARGO_PROFILE_RELEASE_LTO=false CARGO_BUILD_JOBS=4
uv sync --locked
make measures
.venv/bin/python bench/rust_save.py --turns 4 --trace target/rust-trace > target/rust-before.jsonl
```

The clock starts at process launch for the initial answer and at file
replacement for a save. It stops on the complete JSON line. The park has
[32 rows](instant.md). The 23-line [tether](../tests/park/rules/post_tether.rs)
adds or subtracts just over 0.06 mm from the measured distance. S0 starts
1,500.03 mm from P0, so its exact comparison alternates. The 122-line
[clearance rule](../tests/park/rules/post_clear.rs) changes its search
radius across 300.12 mm. Each body is new and each answer must change the
expected key. Both crates contain all 33 rules.

## What reaches the screen

On 32 rows, a changed Rust body now met both targets in this run.
On 100,000 rows it missed the one-second median by 124 ms. All 304
saves finished within two seconds. These are successful changes with
the private target warm and no other build competing for the CPUs.
They include examples, judgement and the last byte of output.
The [workloads and commands](#warm-worker-and-parallel-builds) are below.

| Rule | Rows | Output | Saves | First save, ms | Median, ms | p95, ms | Below 1 s |
|---|---:|---|---:|---:|---:|---:|---:|
| Tether | 32 | JSON | 51 | 1,038 | 607 | 1,025 | 48 |
| Clearance | 32 | JSON | 51 | 685 | 750 | 1,158 | 43 |
| Clearance | 32 | Terminal | 101 | 780 | 743 | 1,114 | 80 |
| Clearance | 100,000 | Terminal | 101 | 1,207 | 1,124 | 1,395 | 17 |

The two initial JSON answers from empty targets took 48.4 and 51.8 s.
A restart, interrupted build or backdated edit can still be expensive.
Arbitrary Rust can carry state, so a new body still runs serially on
every subject, 50,000 on the large map. The terminal comparison checks
all 202 messages against the Python result with the preview line added.

These runs used `ecf32dd` on Linux. The subsequent fixes for Cargo
configuration and blocked reads leave these guests and profiles alone.
A separate four-save clearance trace found a median 428 ms in native
rustc and 279 ms in Wasm rustc, overlapping, with 170 ms in Cargo
outside the jobs. Finishing in the worker cost 4.5 ms, loading the
module 124 ms and checking examples 8.5 ms.

An extra `bench/instant.py --languages rs --rows 32 --turns 1 --edits 0
--verify --no-rss` run checked the live answers against `--once`.
Both startup and the edit agreed. With four other builds competing
for the same CPUs the edit took 2.84 seconds. This single observation
is outside the timing series.

## Before

Four CPUs by quota on an EPYC 9V74, 16 GiB, pinned nightly-2026-12-26,
Python 3.12.14. Milliseconds. One start, one first save and the median
of the next three per rule. Probes add overhead. These short runs locate
work and cannot measure a tail reliably.

| Work | Tether start | First save | Later | Clearance start | First save | Later |
|---|---:|---:|---:|---:|---:|---:|
| Total | 58,926.1 | 10,280.9 | 8,827.5 | 72,771.7 | 8,380.5 | 8,396.3 |
| Cargo outside jobs | 818.4 | 293.8 | 299.1 | 1,176.8 | 364.4 | 343.7 |
| Dependencies and tools | 49,241.3 | 0 | 0 | 57,421.4 | 0 | 0 |
| Run declaration and finish | 35.0 | 29.4 | 28.1 | 37.1 | 29.0 | 31.6 |
| Native rustc | 1,126.9 | 377.9 | 387.0 | 1,562.3 | 480.1 | 371.2 |
| ↳ Check | 151.3 | 46.1 | 52.7 | 190.5 | 54.4 | 48.8 |
| ↳ Code generation | 369.8 | 73.5 | 48.4 | 822.9 | 55.4 | 46.3 |
| ↳ Link | 84.4 | 84.4 | 99.6 | 115.6 | 143.3 | 93.6 |
| Wasm rustc | 7,151.3 | 9,256.3 | 7,969.3 | 11,965.9 | 7,235.5 | 7,384.5 |
| ↳ Check | 261.8 | 141.5 | 159.8 | 143.8 | 185.5 | 145.9 |
| ↳ Code generation | 375.5 | 730.3 | 420.6 | 900.1 | 516.3 | 635.3 |
| ↳ LLVM wait | 5,865.7 | 7,860.1 | 6,637.1 | 9,693.5 | 5,740.3 | 6,066.0 |
| ↳ Link | 60.3 | 48.4 | 45.4 | 50.0 | 41.0 | 55.4 |
| Set up Wasm | 210.8 | 49.4 | 45.9 | 276.4 | 94.3 | 107.1 |
| Examples | 2.9 | 29.1 | 2.4 | 10.6 | 8.9 | 11.6 |
| Judge | 0.3 | 3.0 | 0.2 | 0.3 | 0.2 | 0.2 |

`trace.json` in each turn's directory is a Chrome trace of Cargo,
rustc jobs and the two native programs. The wrappers record wall times
around each process. Dependency time is the union of rustc jobs other
than the rule crate and its declaration binary, including build scripts
and the schema tool. Cargo is the time in Cargo outside wrapped jobs,
including scheduling, build script execution and wrapper overhead.
The native and Wasm rows are inclusive. The rows below each are selected
parts of that time. Medians need not add up.

The three rustc logs give `-Ztime-passes` in JSON. Check sums macro
expansion, resolution, type checking and MIR checks. Code generation
uses `codegen_crate`, including generation of LLVM IR. The LLVM wait is
`finish_ongoing_codegen`, including optimization and emission still in
flight. Linking uses `run_linker`. Check `guest.args` before attributing
that wait to LTO. The profile requests fat LTO but this Cargo invocation
emits both an rlib and a cdylib. There is no `-C lto` on the park command
line and `maybe_perform_lto` takes under a millisecond. Wasm setup includes
Wasmtime compilation and, on first use, the park measurements. Total
also includes polling, copying, loading, examples, judgement and output.

### Inside LLVM

On the original checkout repeat with `LOX_LLVM=1`, `--turns 2` and a
new trace directory. This adds `-Zllvm-time-trace` only to the park
guest. Allow about 1.4 GB for the six `llvm.json` files. These probes
slow down the build considerably. Read each row within this trace
instead of adding it to the clocks above.

| Original guest, ms | Tether start | Save 1 | Save 2 | Clearance start | Save 1 | Save 2 |
|---|---:|---:|---:|---:|---:|---:|
| IR optimization and writing | 5,993 | 6,325 | 6,123 | 6,014 | 6,918 | 6,912 |
| ↳ Inlining pipeline | 3,793 | 4,373 | 4,615 | 4,384 | 4,940 | 4,962 |
| ↳ Inliner pass | 952 | 1,109 | 1,650 | 792 | 1,516 | 1,528 |
| ↳ Instruction combining | 641 | 771 | 672 | 619 | 1,062 | 688 |
| Backend | 1,893 | 2,125 | 2,002 | 2,209 | 2,478 | 2,408 |

On the `opt cgu.0` thread measure from `Annotation2MetadataPass` to
the start of `OptModule` for the park unit, then take its duration
for the backend. The first interval includes the bitcode writer.
Read `Total ModuleInlinerWrapperPass`, `Total InlinerPass` and
`Total InstCombinePass` for the other rows. They overlap. Optimizing
the reusable Rust library dominates even a short rule's first save.

## Change one part

To isolate compiler work, I built successive edits of `post.clear` in a
temporary copy from `instant.checkout`. The native command was
`cargo run -q --locked --bin park-says post_clear`. I used the same
guest command as `lines.rs`, with the options below, then
`lox-schema finish-lines` and the native watch host. I discarded one
preparation build **per row**, then took the median of four new bodies
in ms, with the commands in series. These are component clocks. They
exclude watch startup, polling and map judgement. They include Cargo
startup in each build. Variation of tens of milliseconds is common.

| Guest build | Native declaration | Wasm | Set up Wasm |
|---|---:|---:|---:|
| Original after a separate check | 504 | 8,515 | 112 |
| LTO off, both library types | 449 | 7,728 | 102 |
| LTO off, only cdylib, O3 | 534 | 656 | 95 |
| Same at O1 | 480 | 543 | 101 |
| Same at O0 | 493 | 432 | 127 |
| O1 incremental, 16 units | 445 | 314 | 104 |
| Also omit guest line tables | 467 | 352 | 102 |
| Also omit native debug info | 422 | 306 | 103 |
| Same at O3 | 410 | 291 | 101 |
| O3 incremental, one unit | 480 | 359 | 97 |

* A separate `cargo check --locked -q --lib --profile rule --target
  wasm32-unknown-unknown -p park` cost 324 ms. It checked types
  but had no judge to run. The following optimized build still had
  to emit code. Running it on every edit would delay later builds.
* Set `CARGO_PROFILE_RULE_LTO=off` for the guest command only. Replace
  `cargo build` with `cargo rustc --crate-type cdylib` to avoid emitting
  Rust library code for every public function, including all the example
  builders. This is the large saving. The declaration still uses the
  normal registry. Cargo can link the existing dependency rlibs.
* For the knob trials add `--config profile.rule.package.park.opt-level=1`,
  `--config profile.rule.package.park.incremental=true` and
  `--config profile.rule.package.park.codegen-units=16` as appropriate.
  Remove the line-table override for the guest or set
  `CARGO_PROFILE_DEV_DEBUG=false` for the native command. The live
  profile keeps O3, abort on panic and checked arithmetic. It omits guest
  line tables and uses `finish` to drop unused debug sections. The first
  preview kept the native compilation unchanged.

### Split the crate?

I repeated the O1 incremental trial without guest or native debug info.
In the private copy I moved the generated `kinds.rs` into a local rlib
depending on the same `loxodrome-rules`, with `pub use park_support as
kinds;` in the park. A separate experiment reduced `rules!` to
`post_clear` only. All used the same rule file.

| Crate | Native declaration | Wasm |
|---|---:|---:|
| Existing | 547 | 332 |
| Link prebuilt kinds | 393 | 293 |
| Only one rule | 354 | 261 |
| Both | 321 | 263 |

The separate library saves a little more time but changes type ownership
and needs another manifest and invalidation path. Hiding siblings can
change the registry, hide errors or break cross-rule imports. Neither
change is needed for watch.

### Warm worker and parallel builds

Run the drivers on this branch. Keep unrelated builds off the four CPUs.
For JSON the clock stops at the final newline. For the terminal it stops
at the last expected byte. The [terminal driver](instant_terminal.py) checks
each message against fresh Python results on the same park, plus the Rust
preview line. The two visible keys alternate on every save. Include the
first edit in the median and nearest-rank p95. Count startup separately.

```sh
.venv/bin/python bench/rust_save.py --turns 51 > target/save.jsonl
.venv/bin/python bench/instant_terminal.py --rust > target/terminal.jsonl
.venv/bin/python bench/instant.py --table < target/terminal.jsonl
.venv/bin/python bench/rust_save.py --rule post_clear --turns 21 --trial restart
.venv/bin/python bench/rust_save.py --rule post_clear --turns 21 --trial serial
```

The first preview (`08f7c18`) used the incremental O3 guest and still
ran `cargo run` to attach the declaration. Change one thing at a time.
The restart trial closes the Python worker and stages the tree again,
keeping the same private Cargo target. The serial trial adds
`.NOTPARALLEL:` to the private Makefile. Rustc itself starts anew for
each compilation. All times below are in ms.

| Clearance, 32 rows, JSON | Saves | Median | p95 |
|---|---:|---:|---:|
| Warm worker, parallel | 51 | 995.3 | 1,562.1 |
| Restart worker | 21 | 1,187.7 | 1,671.3 |
| Serial builds | 21 | 1,273.3 | 1,669.3 |

A separate four-save trace of this preview put native rustc at 423 ms
and Wasm rustc at 285 ms, overlapping. No dependency recompiled.
The last Cargo invocation alone took 103 ms at the median. Wasm setup
took 105 ms. Even on the same machine, timings drift between runs.
At the terminal 101 saves took 936 / 1,361 ms on 32 rows and
1,390 / 2,122 ms on 100,000.

The worker already has the schema library loaded. Calling the same
`open`, `fill` and `finish` there checks the stamp and measurement
editions without launching a third Cargo. On 21 new clearance saves
this took 803 / 1,150 ms overall. Omitting debug information from the
private native declaration program as well gave 715 / 1,062 ms over
another 21. To isolate this last change, remove
`CARGO_PROFILE_DEV_DEBUG=false` from `watch-says` in the private copy.
It changes neither the assertion mode nor arithmetic checks. Neither
change touches the build of a kept module.

### Preview now, ordinary build next

For a staged build run `.venv/bin/python bench/rust_edits.py --rules
post_clear --count 7` after preparing the park. On seven fresh bodies
the preview answered in 849 ms at the median. Producing an ordinary
answer immediately afterwards cost another 8,590 ms at the median.
The median of the sums was 9,369 ms. A type check alone gives no verdict.
Running the second build on every save would leave obsolete work competing
with the next edit. Watch only asks for it on a stop, failed example,
load error or high step count. A one-shot or kept run always builds
the usual module.

## Compare the answers

Run the [edit driver](rust_edits.py) at the root after `make measures`.
For parallel runs give each process a different name with `--rules`.
Use `--start` to resume at a particular body. A run seeds the previous
comparison with the preceding body, map and override.

```sh
.venv/bin/python bench/rust_edits.py --seed 42 --count 250 > target/edits.jsonl
```

Each turn saves a changed Rust body, replaces the map and then saves an
override, judging after **each** save. The draws change distances,
counts, thresholds and declarations in `post.clear`, `post.room`,
`post.load` and `post.near`. They include absent tables and fields,
repeated links, trial settings, failed examples, signed overflow and
an out-of-bounds index. The driver uses the live worker and its private
Cargo target. It asks for the preview answer directly, before watch can
replace a stop with an ordinary verdict.

The reference builds with `foreign-plain` in a separate tree and target,
using the unmodified `rule` profile and stamp check. Each comparison
opens a fresh map and rule for that module. The driver checks each
source and module digest against the actual bytes, removes the two
module digests and preview label, then requires identical JSON including
examples, calls, findings, gaps, stops, trial results, keys, order and
diffs. It also compares the declarations and counts any differences in
the lists of imported readings separately. A wrong answer fails the run
at that edit. Do not enable a preview that differs.

The two clocks on a body record the preview and then the **additional**
wait for an ordinary module and answer. They exclude the terminal,
polling and the next two edits. Use one process on an idle machine
for timings. Parallel comparison runs compete for the same CPUs.

### Results on the park

With seed 42, the first 250 bodies per rule gave **3,000 matching
answers** across 1,000 distinct source digests. There were 1,000 Rust
edits, 1,000 map edits and 1,000 settings edits. The imported readings
also agreed in every comparison. These counts come from runs on
`caa9ab9` with the high-cost and blocked-read guards enabled. Each row
includes normal and trial results. Stops and failed examples can
occur together.

| Rule | Answers compared | Findings | Gaps | Stops | Answers with failed examples |
|---|---:|---:|---:|---:|---:|
| post.clear | 750 | 3,839 | 1,076 | 27 | 27 |
| post.room | 750 | 3,830 | 952 | 27 | 27 |
| post.load | 750 | 762 | 1,526 | 75 | 27 |
| post.near | 750 | 11,590 | 1,630 | 27 | 27 |

## Which answers to trust

A separate comparison changed only the original Cargo manifest and
Makefile to the new ones, with a clean target per revision. The ordinary
tether and clearance modules were byte-identical at 19,931 and 59,804
bytes. Both versions with line information were byte-identical too
(3,383,027 and 3,435,076 bytes). Only a live Rust watcher asks for the
[preview](../docs/watch.md#rust-previews). It still checks all siblings,
including their types, and verifies the declaration against the guest.

An independent check tried overflow, a bounds trap, undo, two saves
during one build, replacement with an old timestamp and interruption.
It found that overriding just the watch profile could disable overflow
checks. With four slides, multiplying the count by `1_i64 << 62` wrapped
in that trial while the ordinary rule stopped. The override now selects
the ordinary build and the same check stopped as expected. The two
rapid edits produced the latest count, as did the backdated edit.

Feeding a count through `std::hint::black_box` 20 million times also
tested a successful but costly call. The preview requested confirmation
and watch reported only the ordinary finding. A blocked import can
replace the Wasm instance, losing the cost of its last call. A host test
reproduced this with a missing table. The guard now runs before the
instance can be replaced. The headroom is a heuristic. No sample can
prove equivalent step counts or trap behaviour for arbitrary Rust.
