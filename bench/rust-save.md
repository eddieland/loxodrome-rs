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
