# Build a wheel

Skip this step if you have a current wheel. Allow extra time for a first build.
From a source checkout with uv, a C compiler and rustup, run

```bash
cd loxodrome
uv build --wheel --python 3.12 --out-dir dist
```

Take the wheel from `loxodrome/dist/`. Use the same Python and operating
system for the [tutorial](tutorial.md). A recipient of the wheel needs no Rust.

For the table examples, install the Arrow and Shapely extras.
For arrays, install the vectorized extra. From a project with the wheel
already installed, add the extras by name.

```bash
uv add 'loxodrome[arrow,shapely,vectorized]'
```
