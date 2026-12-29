# Repeat the comparison

Use a trusted checkout, the [usual tools](../../CONTRIBUTING.md), a local Chromium
and Playwright for Node. Use a second checkout of
[`a80e9a2`](https://github.com/eddieland/loxodrome-rs/tree/a80e9a27f0f9fd5a9d43be0c4e67a82269cfe0a9)
at `../inside` with its own locked environment for the block. Start in this checkout.

```sh
uv sync --locked
make measures types
cargo build --locked --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine
cargo build --locked -p loxodrome-compiler -p loxodrome-schema
.venv/bin/lox check tests/park
.venv/bin/pytest -q tests/test_settings_decorator.py
CHROMIUM=/usr/bin/chromium node docs/settings-decorator/compare.mjs
bash docs/settings-decorator/foreign.sh
npm install --prefix target/tools pyright@1.1.414
.venv/bin/python docs/settings-decorator/typos.py ../inside "$PWD/target/tools/node_modules/.bin/pyright"
(cd ../inside && .venv/bin/python docs/settings-inside/watch.py)
.venv/bin/python docs/settings-decorator/watch.py
```

The [park check](compare.mjs) extracts 9811564 under `target/decorator_*`.
It keeps the Python sources under their original import paths, copies the
same measurement Wasm to both builds, compares preview and applied diff,
and checks a second preview is empty. Compare all bytes including schema,
examples and the module section. For every map with defaults, room and
room-unknown, compare complete native and page reports including trials,
keys, gaps, passes, findings, builds and stops. The page imports
`page/index.mjs` in Chromium with requests answered locally. Omit
`CHROMIUM` for Node. The native call is `core.judge_files`. Neither is
given the source digest, which changes on migration.

For an independent tag check, repeat the Python-only extraction in a clean
v0.1.0 checkout with its own extension. Run that checkout's
`.venv/bin/lox compile tests/park --out before` from the extraction root.
Pass `BASELINE` pointing to that output and `PARK_MEASURES` pointing to its
measurement Wasm to the comparison command. That is how the recorded run
checked the original release. Rebuilding measurements in another directory
changed their edition in five modules. The same binary is needed on both sides.

[Foreign builds](foreign.sh) use the normal compiler, registry and schema
tools in a scratch park. The Rust build also saves the direct build as
`unprojected.rs.wasm`. Rust retains a copy of the source stamp in a data
segment. [The sketch](guest.py) removes the two literal builder calls before
compiling guest code. It compares the two declarations, requires the guest's
own calculated stamp and carries over only the defaults. The ordinary stamp
check still runs. This experiment only handles the shown declaration.

[Typos](typos.py) counts every physical line, then separately counts lines of
`@rule` and the marked block including delimiters. Count occurrences of each
limit name after its first within those declarations, including overrides.
Both checkers must accept the clean controls. Pyright is the editor diagnostic
engine run from the command line. No completion UI or time to first underline
was measured. The maintenance counts use `git diff --numstat 9811564 HEAD`
in compiler, engine, Python, Rust and schema source directories and
`typescript/rules.ts`, excluding tests, generated files, sketches and docs.

[Watch](watch.py) uses 30 alternating saves per warm process. It changes
post.clear to a local limit of 1050 or 1200 mm around a frame about 1106 mm
away. Each change must flip the finding. The first interval ends after
`fill_settings`. The second includes examples, applying settings, judging and
assembling results. The third spans the save through the JSON reply, including
40 ms polling and the quiet period. Direct edits must keep the module and make
zero measurement calls. Constant edits must invoke the compiler.
