# Find a heavy branch in ten minutes

Start with an empty folder named `orchard`. Use underscores
in place of hyphens. By the end you will have a map you can open in a browser. One tree has too many apples. One has no count.

## Install the wheel

Use a current **project wheel** with the `lox` command. The older package
on PyPI only covers distances. If you need to build the wheel, follow
[the build steps](install.md) first.

Put the matching `.whl` in this folder. Use a shell on Linux or macOS
with uv. These steps use a CPython 3.12 wheel. Match the Python major and minor numbers to
yours so uv can resolve the optional extras too.

```bash
uv init --bare --python '==3.12.*'
uv add ./*.whl
mkdir rules data
```

## Write four files

Save each block under the name above it. The schema describes a tree.
The Python function counts apples. The TOML beside it allows three.
The map has three rows. Positions are **longitude, latitude** in
billionths of a degree. The examples in `draw` use local metres east and north.

```{include} ../../loxodrome/README.md
:start-after: "including removing unused imports."
:end-before: "Run from this directory."
```

## Test the rule

Stay beside `schema.toml`. Only run source commands on trusted files.
They import Python code. Ruff may format and fix your files.

```bash
uv run lox try rules/tree_load.py
```

This creates `kinds.py` for the import of `Tree`. Look for `3 examples` and
`nothing is wrong that a machine can see`. A missed branch is a path
the examples did not take. Fix any `wrong` before going on.

## Find B on the map

```bash
uv run lox judge . --map data/rows.json --json > run.json
uv run lox report . --map data/rows.json --report run.json --out trees.html
```

Open `trees.html` in a browser. The initial list says **0 findings**.
Select **Trial 2**, then **Map**. Select B. Its key is `tree.load/B`.
The pin is at longitude 0.000010000°, latitude 0°.
B carries four apples. A passes at three. C gives a gap because nobody
counted its apples. This is a trial, so the command exits with 0.
In `run.json`, look in `tried.findings` and `tried.gaps`.

[Make the rule count](judge.md) or [compare two runs](compare.md).
