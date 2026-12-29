# The cost of an empty Rust target

At `8e5b637`, every `lox watch` save used a new private Cargo target.
On the 32-row park, the median for three new bodies of `post.clear`
was 88.2 seconds, up from the [earlier 67.5-second median](instant.md)
on `19c0434` without probes. Compiling dependencies and tools took
72.8 seconds at the median. Waiting for the optimized park guest
to finish took another 9.1 seconds. The spatial index was already built.

## Reproduce

Copy [the driver](watch_rust_cost.py) into `bench/` in a trusted checkout
of `8e5b637`. The other probes and the park generator are at that revision.
Run from the root on Linux with Bash 5. The commands below prepare the
same packages, measurements and compiler settings.

```sh
export CARGO_PROFILE_RELEASE_LTO=false CARGO_BUILD_JOBS=4
uv sync --locked
npm ci --no-audit --no-fund
make measures
.venv/bin/python bench/watch_rust_cost.py > target/rust-cost.jsonl
```

Linux 6.18.64 x86-64, AMD EPYC 9V74, four CPUs by quota, 16 GiB,
Rust nightly-2026-12-26, Python 3.12.14. These runs used the installed
packages and prebuilt park measurements from the same revision.

The driver copies the workspace and runs `lox watch --json` on 32 rows
with all 33 rules still in the crate. Each edit changes the search radius
in the Rust file so both nearby posts enter or leave the findings. The
driver checks this and emits the hash of each JSON reply, excluding
the call counter. The clocks run from launch or atomic replacement of
the source file through the final newline. The wrappers add overhead.

## Where the milliseconds went

One startup, then three saves. With only three values, nearest-rank p95
is the maximum. These observations locate the work. Use a longer run to
estimate the tail. Medians need not add to the median of the total.

| Work | Startup | Save median | Save p95 |
| --- | ---: | ---: | ---: |
| Total | 92,025.63 | 88,238.96 | 92,688.30 |
| Notice and settle | 292.62 | 14.76 | 22.47 |
| Start processes | 756.68 | 447.49 | 1,372.08 |
| Stage the workspace | 47.49 | 35.80 | 68.98 |
| Compile dependencies and tools | 75,555.63 | 72,835.49 | 76,590.01 |
| Compile the native declaration | 2,250.13 | 1,549.02 | 1,877.41 |
| Compile the Wasm guest | 11,525.19 | 10,840.87 | 12,488.12 |
| ↳ Wait for optimization and emission | 10,225.22 | 9,125.50 | 10,480.87 |
| Run the declaration and finish the Wasm | 39.10 | 48.43 | 48.69 |
| Cargo outside those jobs | 1,078.02 | 707.92 | 829.34 |
| Set up Wasm | 235.41 | 134.28 | 332.91 |
| Run examples | 8.06 | 11.10 | 11.19 |
| Load map | 0.07 | 0.00 | 0.00 |
| Build or consult the index | 0.01 | 0.01 | 0.03 |
| Judge | 0.20 | 0.33 | 0.42 |
| Diff and write | 0.94 | 0.68 | 11.81 |
| Other | 236.09 | 320.25 | 682.72 |

The dependency clock covers other rustc jobs, including crates used
by the build script and the schema tool. Overlapping jobs count once,
giving precedence to the rule crate. Cargo includes scheduling and
running build scripts outside those jobs. The optimization row is
part of the guest row. It sums rustc's `finish_ongoing_codegen` and
`maybe_perform_lto`, which include waiting for emission.

The first nearby lookup times the lazy index. On a save it finds
the index built on the first turn. Output starts with the diff.
The remainder includes private target cleanup and reading build
outputs. See [the save comparison](instant.md) for the runs without
these probes.

The three Cargo invocations below contain many of the same jobs as
the table above. Each turn ran the three commands in series. The
finisher compiled the schema tool again in a fresh target even though
the watch process already had access to the schema library.

| Cargo command | Startup | Save median | Save p95 |
| --- | ---: | ---: | ---: |
| Run `park-says` | 27,892.31 | 25,715.34 | 31,081.72 |
| Build the park guest | 30,692.97 | 32,264.91 | 34,038.25 |
| Run `lox-schema finish-lines` | 31,862.80 | 25,066.08 | 29,360.58 |
