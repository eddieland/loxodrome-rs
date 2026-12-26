# What comes in a package

## Before 0.1.0

I built commit `d4e3476` with `maturin build --release --locked -i python3` in `loxodrome/`.
That checkout still called itself 0.0.1. This measures the checkout, which already linked Wasmtime and
the native host for measurements and pieces. The older PyPI distribution only supplied distances.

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

## 0.1.0

The [wheel README](../loxodrome/README.md#rules-on-a-map-of-your-own) is the complete example.
The command loads Python source and can rewrite it with Ruff. Use only trusted source.
The compiler, rule checks, Wasmtime host and profiler live in the same extension as distances.
The Rust binaries and the extension share the command functions. Make calls `lox` and opts into checkout
builds for Rust, TypeScript and custom measurements. A compiled measurement can travel in `measures/`.
In a folder with several languages, each stem counts once in Python, Rust, TypeScript order.
A foreign-only rule stops a wheel build with guidance. It is never silently omitted from a judgement.

`try` can use an empty map. `judge` and `profile` require data. The first JSON file by name in `data/`
wins, followed by the sibling `data/FOLDER.json` convention. Use `--map` to select another.
`--json` prints the machine report, including `tried`. A finding alone is success.
The native commands return 1 for a failed check or a stopped active rule, 2 for usage or compiler errors.
Tool failures propagate their own status. GNU make itself returns 2 for a failed recipe.
`profile` saves both the previous module and report after success and accepts `--against FILE` or `--against clean`.
The ordinary module from `compile` is for distribution. Profile modules have source lines and stay local.

### Wheels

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

The [private package](../page/README.md) handles a whole map with trusted compiled modules, including measurements,
profile overrides and example checks. The viewer uses the same function. The public API does not include the
editor, incremental edits, pieces, profiling, source compilers or a fuel limit for arbitrary WebAssembly.
Use a worker with a deadline if a long-running module could freeze the page.
