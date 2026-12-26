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
