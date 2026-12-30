# Choose or build a wheel

Install the published package with `uv add loxodrome` in a uv project.
If you receive a wheel directly, use a trusted builder. Record the source
commit and wheel filename with your project.

The project targets CPython 3.12–3.14 on Linux (x86-64 or arm64,
glibc 2.28 or newer) and macOS (Apple silicon). The 0.1.x
versions also run on [CPython 3.10 and 3.11](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rule-stability.md#python-310-and-311).
Check the wheel filename against your operating system, processor and Python.

- `cp312-abi3` covers CPython 3.12–3.14 in the project’s test range.
  A local build has this tag too.
- Of the 0.1.x wheels, `cp310-cp310` needs CPython 3.10 and `cp311-abi3`
  covers 3.11–3.14.
- A local build can require a newer system. For example,
  `manylinux_2_35_x86_64` needs x86-64 Linux with glibc 2.35 or newer.

## Build from source

Skip this step if you have a compatible wheel. A first build takes extra
time. Start at the root of a [source checkout](https://github.com/eddieland/loxodrome-rs/blob/main/README.md)
with uv, rustup and a C compiler.

```bash
cd loxodrome
uv build --wheel --python 3.13 --out-dir dist
```

The wheel is in `loxodrome/dist/` relative to the checkout root. Without
`--out-dir dist`, uv uses `dist/` at the workspace root.

## Use the wheel

Follow the [tutorial installation steps](tutorial.md#install-the-wheel).
For distances alone, stop after adding the wheel.

For the table examples, install the Arrow and Shapely extras.
For arrays, install the vectorized extra. From a project with the wheel
already installed, add the extras by name.

```bash
uv add 'loxodrome[arrow,shapely,vectorized]'
```
