# What comes in a package

For current platforms see [Wheels](#wheels) and [JavaScript](#javascript). For maintainers see [publishing](publishing.md).

## Before 0.1.0

I built commit `d4e3476` with `maturin build --release --locked -i python3` in `loxodrome/`.
That checkout still called itself 0.0.1. This measures the checkout, which already linked Wasmtime and
the native host for measurements and pieces.

I installed the 6,174,178-byte CPython 3.12 wheel in a new uv project outside the checkout on Linux x86-64.
I wrote an orchard schema, a Python rule with its limit in TOML and three examples, and a three-tree map.

- `uv add` in an empty directory needed `uv init --bare` first. The old README pointed back to the repository
  for an example with a schema, settings, examples and map. The examples linked from `AGENTS.md` were not packaged.
- `lox check .` generated `kinds.py` and passed all three examples. `lox layout .` and
  `lox said . rules/tree_load.py` produced JSON. `lox types` printed TypeScript row types.
- `make try` found no Makefile. `lox try`, `judge`, `compile` and `profile` each exited 2 as unknown commands.
  The wheel had no mypy or Ruff, no compiler, no way to invoke the native whole-map checks and no profiler.
  The checkout supplied those through uv and Cargo, including budgets, map discovery and previous profile files.
- The separate `loxodrome info` launcher needed Typer from the development group. The development commands
  remain available as `python -m loxodrome.cli` in a developer environment.
- The viewer and Rust and TypeScript builds needed the source tree, a WebAssembly toolchain and, for TypeScript,
  Node and its compiler. Custom measurements in Rust also needed a build outside the package.

## The 0.1 series

The [wheel README](../loxodrome/README.md#rules-on-a-map-of-your-own) shows a rule with a separate settings file.
Since 0.1.1, [`lox init`](command.md) creates a starter project with settings on the Python decorator.
The command loads Python source and can rewrite it with Ruff. Use only trusted source.
The compiler, rule checks, Wasmtime host and profiler live in the same extension as distances.
The Rust binaries and the extension share the command functions. Make calls `lox` and opts into checkout
builds for Rust, TypeScript and custom measurements. A compiled measurement can travel in `measures/`.
In a folder with several languages, each stem counts once in Python, Rust, TypeScript order.
A rule with only Rust or TypeScript source stops compilation with guidance. It is never silently omitted
from a judgement. Building Rust rules would require Cargo, the WebAssembly target, crate dependencies and
the schema build scripts. TypeScript would add Node, the TypeScript compiler and the build scripts that
translate its syntax. Both can still be distributed as compiled modules to the JavaScript host.

Two independent first runs used only the 0.1.0 wheel and its README. One checked spare beds, including a missing
count. One checked runway lengths at a minimum. Both ran all four commands. These trials led to the notes
on wheel tags, units, where to expect a finding on a line and how to test the smallest violation.

Without a map, `try` runs just the examples. Every map file needs a coordinate system.
The smallest map is `{"crs":"OGC:CRS84"}`. `judge` and `profile` require data. The first JSON file by name in `data/`
wins, followed by the sibling `data/FOLDER.json` convention. Use `--map` to select another.
`--json` prints the machine report, including `tried`. For `lox judge` and `lox-judge` the first matching status wins.
Usage or setup errors return 2, a refused map 3, a stopped active rule 1, and an active rule or schema finding 4. Otherwise the status is 0, even with gaps.
Trial results leave the status unchanged. `make judge` treats 4 as success. A failed example in `lox try` returns 1.
Tool failures propagate their own status. GNU make itself returns 2 for a failed recipe.
For an explicit map use `lox try RULE --map FILE` or `lox-try SCHEMA.json MAP.json RULE.wasm`.
Use `--json` for a long list and `lox profile FILE --map FILE` for timing.
`profile` saves both the previous module and report after success and accepts `--against FILE` or `--against clean`.
The ordinary module from `compile` is for distribution. Profile modules have source lines and stay local.

### Wheels

The [installation guide](python/install.md) explains wheel tags and local builds. For a published wheel, start with the [PyPI example](../loxodrome/README.md#start-an-empty-project).

| Platform | Artifacts | Installation checks |
| --- | --- | --- |
| Linux x86-64, glibc 2.28+ | cp310 and cp311-abi3 | ubuntu-24.04, CPython 3.10–3.14 |
| Linux arm64, glibc 2.28+ | cp310 and cp311-abi3 | ubuntu-24.04-arm, CPython 3.10–3.14 |
| macOS arm64 | cp310 and cp311-abi3 | macos-15, CPython 3.10–3.14 |

One shared wheel per platform starting at 3.10 fails to compile. Running
`cargo check -p loxodrome-python --features pyo3/abi3-py310` fails with E0432 at
`loxodrome-rs/src/python.rs`. The distance bindings use `PyBuffer` for contiguous numeric data.
PyO3 only exports it in the limited API from 3.11. The full API keeps 3.10 working.
Use ordinary GIL-enabled CPython. The release has six wheels and fifteen install checks, with no source
fallback that could unexpectedly require a Rust compiler.

- Intel macOS would add two wheels, five installs and a native Intel Mac runner. The x86-64 backend already
  runs on Linux. Verify the deployment target, dependencies and executable memory for Wasmtime on Intel macOS.
  Cross-compilation alone cannot run those checks.
- Windows x86-64 would add another two wheels and five installs. Use MSVC runners, port the POSIX install
  harness to Python or PowerShell and test the Windows launcher, `Scripts` directory, path separators and drive
  letters, source locations, long paths and Wasmtime. The compiler currently translates POSIX paths into
  Python module names. Windows arm64 would need its own runner and matrix again.

### JavaScript

The npm package [`@eddieland/loxodrome`](../page/README.md) handles a whole map with trusted compiled modules, including measurements,
profile overrides and example checks. The viewer uses the same function. The public API does not include the
editor, incremental edits, pieces, profiling, source compilers or a fuel limit for arbitrary WebAssembly.
Use a worker with a deadline if a long-running module could freeze the page.

In TypeScript rule sources, `loxodrome/rules` maps to [the checkout's rule library](../typescript/rules.ts)
through [tsconfig.json](../tsconfig.json). The npm package exports `judge` and the engine for running compiled rules.

### Measured sizes

Release builds on the same x86-64 Linux machine, with the pinned compiler and thin LTO.
These local files carry `manylinux_2_35`. The release workflow builds in `manylinux_2_28`.
Sizes vary with the platform and toolchain.

| File | Download bytes | Unpacked bytes |
| --- | ---: | ---: |
| Checkout before packaging, CPython 3.12 | 6,174,178 | 21,206,916 |
| 0.1.0, CPython 3.10 | 7,705,104 | 27,572,415 |
| 0.1.0, CPython 3.11 stable ABI | 7,700,309 | 27,563,046 |
| 0.1.0, npm tarball before scoping | 529,596 | 3,775,492 |

The shared wheel adds 1,526,131 bytes (1.46 MiB) to the checkout wheel. This is the net difference,
including the ABI change. The compressed native extension accounts for 1,277,355 bytes of the increase
and the extra license and copyright files for 242,633. Wasmtime was already in the baseline.
On Linux x86-64 with CPython 3.12 the separate dependency wheels total about 27 MiB, mostly mypy and Ruff.
These checkers run under the installed interpreter without a development group or a separate install.

The release builds regenerate notices from the locked Cargo graph across targets and the pinned Rust distribution.
For the same contents locally, run `python3 .github/scripts/notices.py` before building, then
`cd loxodrome` and use `maturin build --release --locked --features abi3 -i python3.11 --out dist`.
For 3.10 omit `--features abi3` and use `-i python3.10`. From the repository root,
`bash .github/scripts/wheel.sh loxodrome/dist/*abi3*.whl 3.11 3.12 3.13 3.14` exercises the README
outside the checkout. Run the same script with the other filename and `3.10`.

## When a rule runs

The editor in the source checkout schedules rules this way. The public npm `judge` call runs a whole map on request.

`when` in the file of the rule is the first time that makes sense for it. A page runs each rule at its time ([`page/when.mjs`](../page/when.mjs)), and measures:

| `when` | Starts | All rules of this time together may take |
| --- | --- | --- |
| `instant`, also if it is left out | with each change | 16 ms |
| `debounced` | when nothing changed for 300 ms | 300 ms |
| `on demand` | when somebody asks | 30 s |
| `batch` | not in a page. `lox-judge` runs all rules | anything |

```js
const rounds = new Rounds(core, rules, { show });  // show() is called when debounced answers are there
rounds.changed();                                  // after each edit, with the new map open
rounds.ask();                                      // somebody wants to know the rest
rounds.report();                                   // as report(core, rules), with `rules` beside it
```

If the median of five rounds exceeds the budget, the slowest rule moves to the next time slot. Show the timing and status from `rules` in the report. An answer may be current, stale or missing. Until the rule sees the latest edit, an empty list of findings proves nothing. Calling `rounds.opened()` for a new map restores the original schedule.

A rule that asks for more than the usual steps in [`budgets.toml`](../tests/park/budgets.toml) gets them. A run that is in a hurry says how much it grants, and names in `stopped` what it left out: `lox-judge --budgets budgets.toml --grants 5`.
