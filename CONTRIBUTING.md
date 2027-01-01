# Work on this repository

For people and agents who change the engine, a library or a tool. How each part works inside, and why, is in [the wiki](docs/wiki/Home.md). To write or review a rule, [choose a skill](AGENTS.md).

Edit the guides in [skills/](skills/). Keep each skill and its references
in one folder so a reader can [install it](docs/skills.md) on its own.
`make test` [runs the commands and compiles the examples](tests/test_skills.py).
See the [trial tasks and results](docs/skill-trials.md).

## Source tour

| Where | What to look for |
| --- | --- |
| [`example/`](example/playground) | A playground with one kind, one rule and a [small map](example/data/playground.json). |
| [`schema/`](schema) | Reads the TOML description of the map and generates types for each language. |
| [`engine/`](engine) | Points, lines, areas, links, typed columns and measurements. It knows no kind of feature by name. |
| [`loxodrome/`](loxodrome/README.md) and [`python/`](python) | Python rules and the PyPI package. The extension brings the Rust crates together in one library. |
| [`rust/`](rust) and [`typescript/`](typescript) | Rule libraries for the same schema. |
| [`compiler/`](compiler) | Compiles Python and TypeScript rules to WebAssembly. |
| [`digest/`](digest) | Identifies the schema and files a rule was built for. |
| [`page/`](page) | Browser host. Start with `index.html` or use `make show` for your own map and rules in `show.html`. |
| [`host/`](host) | Native Rust host with memory and step limits. See [nightly runs](docs/large-maps.md) and the [sixty-rule benchmark](bench/full-size.md). |
| [`cli/`](cli) | `lox-rs`, a command for compiled rules without Python. [What it does and what differs from `lox`](docs/rust-command.md). Private, and not in the wheel. |
| [`contract.md`](contract.md) | What a module supplies and how hosts run it without Python or the compiler. |
| [`profile/`](profile) | Time by source name and line with `make profile rule=FILE map=FILE`. |
| [`loxodrome-rs/`](loxodrome-rs) | [Distances, bearings, areas and point-set comparisons](docs/distances.md) in Rust, also available in Python. |

## Build and test

You need `make`, [uv](https://docs.astral.sh/uv/), [rustup](https://rustup.rs) and Node 22.13 or later. uv brings Python, and rustup the toolchain that `rust-toolchain.toml` names.

TypeScript also needs [pnpm](https://pnpm.io/installation). `corepack enable`
supplies it with Node 22 and 24. `package.json` pins the version and its hash,
and `make` installs the packages of `pnpm-lock.yaml` when a target needs them.
npm stays for the upload of `@eddieland/loxodrome` and the test that installs it.

While editing, `make quick` checks Rust formatting and runs Ruff on the
submitted files. It keeps its tools in `target/quick` and needs no native
Python extension. Add `types` to check TypeScript too. `make docs-imports`
sorts the imports of the Python in Markdown. Try one test below
for the behaviour you changed.

```bash
make library
```

```bash
make lint test
```

```bash
make test-native
make test-package
make test-frozen
```

The first checks the Python package and `loxodrome-rs`, including distances
and the types of `loxodrome.rules`. The second runs format, lint and type
checks and the Rust and Python tests. The third builds the rules of
`tests/park` in all languages and compares every host with Python. It takes
some minutes the first time. The fourth packs `@eddieland/loxodrome`
and runs a consumer outside the checkout. It needs the `rust-docs` toolchain
component for license texts. The last rebuilds the [frozen rules](tests/frozen)
in all three languages and checks their answers. For edits to that folder,
[append a change and give the repair](docs/rule-changes.md).
On four cores, try `make lint test workers=3` to share the Python tests
by file. Leave out `workers` to run them in order. `make help` lists the rest.

CI runs these checks on each pull request. To repeat one Rules job, run
`make ci-hosts`, for example, replacing `hosts` with the name in the log.
Follow `ci-surveys` with `make hunt` and `ci-packages` with `make test-package`.
`ci-replay` checks profile counts and samples each engine call to compare
source lines. The early check runs `make quick types` and checks migration
notes. Only `ci-passed` reports the result of all jobs together.

The first GitHub Actions run at `f72b177` started with an empty cache on
29 December at 11:12 am Eastern. All checks passed in **10.1 minutes**
from the start of the run through `ci-passed`, down from 20–24 minutes.
The jobs below ran in parallel until `ci-passed` collected their results.

| Job | Minutes |
| --- | ---: |
| Rules / hosts | 9.71 |
| Rules / surveys | 8.31 |
| Rules / explain | 8.21 |
| Rules / packages | 7.80 |
| Rules / replay | 7.61 |
| Rules / python | 6.16 |
| Rules / rust | 6.03 |
| Package / Python 3.10 | 3.28 |
| Package / Python 3.13 | 2.71 |
| Rules / format, types and migration | 0.51 |
| Wrong passes / rational geometry | 0.50 |
| `ci-passed` | 0.20 |

Run `make docs` for the Rust reference, including optional features.
Open `target/doc/loxodrome_rules/index.html` for rules or
`target/doc/loxodrome_rs/index.html` for distances. The crate list
links to the engine, host and tools. Keep examples small enough to
run on each change. Both `make lint` and `make test` check the pages
and run doctests. `make lint test` does that work once.

See [the review](docs/rustdoc-review.md) for coverage, exceptions and
checks at the limits. The [Rust release guide](docs/publishing-crates.md)
covers local package verification and the steps for the owner.

One test in seconds:

```bash
cargo test -q -p loxodrome-engine nearby
```

```bash
cargo test -q -p loxodrome-cli --test contract   # exit codes, --json, help and refusals of lox-rs, without Python
```

```bash
uv run pytest -q tests/test_schema.py
```

```bash
cd loxodrome && uv run maturin develop && uv run pytest -q tests/test_ops.py
```

## Run the playground from the checkout

A program of your own judges with [`host/`](host/src/lib.rs), or runs its command: it checks the examples of each rule, judges the map and prints the report. `make test-native` builds what it needs.

```bash
target/debug/lox-judge page/schema.json example/data/playground.json page/swing_room.py.wasm
```

```bash
make judge use=example/playground   # any folder: its map and all of its rules, as lines. json=1 for the whole report
```

```bash
make show use=example/playground    # the same in a page of its own, with the map drawn, in target/show/
```

```bash
make bench       # open, judge and edit three invented maps in the native host and in Node
```

```bash
make check       # the rule on its examples, and the small map
```

```bash
make quick       # Rust formatting and Ruff, without building the Python extension
make lint test   # lint, types, documentation and the Rust and Python tests
```

```bash
make test-wasm   # what a page loads, in Node
```

```bash
make test-native # the same modules outside of a browser
```

Compare [generated rules](tests/random_rules/README.md) across Python, TypeScript and Rust with `make test-random-rules`. This also runs in `make test-native`.

```bash
make test-page   # drags a swing in Chromium and compares with Python. Needs pnpm add -g playwright
```

## How to work

- One concern to a pull request, kept small. Its title is a short imperative that a person can read: "Name the example that fails". It becomes the commit.
- Say what changed, how you checked it, and what you could not check. Name each effect on what others call: the package, the contract, the form of a rule.
- A fix comes with a test that failed before.
- Tests need no network and no large data, and give the same each time. All maps here are invented.
- Never commit a secret.
- A change is finished when its text says the same as the code: the README, `AGENTS.md`, [`contract.md`](contract.md), and the page of the [wiki](docs/wiki/Home.md#where-to-begin) on the part that you change. A merge publishes that folder.
- The README is for someone who has never seen the project: what it is for, one example, how to install it, and whether it fits. A new feature goes on its page in [`docs/`](docs) or in [`RULES.md`](RULES.md), not into the README. Change the README when one of its own sentences stops being true, or when a page needs a place in its table.
- The message of a commit says what changed and why. No trailers and no links to where it was made.

## What has to stay true

- **The engine knows no kind of thing by name.** What there is on a map stands in a schema, and what only one schema needs is [a measurement of its own](docs/geometry.md#measurements-for-all-three).
- **No language of rules is built in.** The engine and its hosts see numbers and the data of [`contract.md`](contract.md), and need neither Python nor a compiler. A rule in any language gives the same answers in each host.
- **Easy to read comes before fast,** in rules above all.
- What nobody knows is never guessed. A rule that lacks a value says so.
- Keep one current contract for maps, modules and reports. For a change to a [promise to rule authors](docs/rule-stability.md), show the break, explain the repair and automate edits where possible. Update readers, writers, examples and documentation together. Use `format` and `words_of_core` to diagnose a mismatched build.
- Keep one contract across all hosts. Change `format` when the data changes meaning and `words_of_core` when an engine word changes meaning. Refuse a mismatch with one sentence explaining what to rebuild.

## Conventions

- Units are in names: `_m`, `_mm`, `_deg` for an angle in degrees, `_rad` in radians. Map coordinates are `[longitude, latitude]` in integer nanodegrees. The distance library uses named latitude and longitude arguments.
- Python: 3.12 and later, `ruff` and `pyrefly check`. What others call stands at the top of a file, `_private` helpers after it. Docstrings where a name does not say enough, with units and what is raised.
- Rust: small modules and explicit imports. Unit tests stand in the module that they test. Public items say what they give, when they fail and when they panic, and `unsafe` says why it is safe.
- `loxodrome/src/loxodrome/_loxodrome_rs.pyi` follows whatever the native module exports, in the same commit.
- After `make -C loxodrome clean`, run `uv sync --reinstall-package loxodrome` in this folder. The examples and the Python package share the root uv workspace and its environment.
- Texts are short and plain. A comment says why, and the code says what.

[Releases](docs/publishing.md) are a maintainer's.
