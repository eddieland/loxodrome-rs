# Find a heavy branch in ten minutes

Start with an empty folder named `orchard`. Use underscores
in place of hyphens. By the end you will have a map you can open in a browser. One tree has too many apples. One has no count.

## Install the wheel

Loxodrome 0.1.1 includes the `lox` command and lets you put settings
on `@rule`, as this tutorial does. You can also keep settings in a
[separate file](https://github.com/eddieland/loxodrome-rs/blob/main/docs/settings-decorator.md).

In the empty folder, run `uv init --bare --python '==3.12.*'` and then
`uv add 'loxodrome>=0.1.1'` to install from PyPI.

If you [built a wheel](install.md#build-from-source), put the matching
`.whl` in the empty folder and use these commands instead. Choose the
Python minor version your wheel supports.

```bash
uv init --bare --python '==3.12.*'
uv add ./*.whl
```

Make the two directories beside `pyproject.toml`.

```bash
mkdir rules data
```

## Write three files

Save each block under the name above it. Positions are **longitude, latitude**
in billionths of a degree. The examples in `draw` use local metres east and north.

```{include} ../tree-example.md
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
