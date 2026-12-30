# Repeating the width comparison

Work from this checkout on Linux with Node 24. Make a second checkout of
the base (`954d37f`) beside it, called `before`. Each needs its own Python
environment. Use the same toolchains. Nothing here needs a real map.

```sh
(cd ../before && uv sync --locked && make page/engine.wasm)
uv sync --locked
make measures page/engine.wasm
node bench/width/maps.mjs
uv run lox check bench/width
uv run lox profile bench/width/rules/odd_width.py --map target/width/row.json --against clean
```

Time the same judge on a loaded map, including collecting the findings.
Run the host helper on the **base** extension so it gets no help from
the new engine. The first sweep warms up. All sweeps start empty.
The last two columns give a report digest and the individual CPU times
in ms including warmup. Compare the digests within each map. The two
columns before the digest give Linux peak RSS in KiB and the number
of answers held by the experimental helper. RSS includes loading the
map and checking answers outside the timer.

```sh
for map in row row-cheap park park-cheap solo solo-cheap large large-cheap original
do
    runs=15
    case "$map" in large*) runs=3 ;; original) runs=7 ;; esac
    ../before/.venv/bin/python -m bench.width.run baseline "$map" "$runs"
    .venv/bin/python -m bench.width.run engine "$map" "$runs"
    if [ "$map" != original ]; then
        ../before/.venv/bin/python -m bench.width.run helper "$map" "$runs"
    fi
done
```

The park uses the paired drawings from `draw(42, 1024)` as banks.
`original` runs the six rules from `bench/answers.py` on that park as
drawn. `solo` has no neighbours. Cheap variants keep just the ends.

For the page, compile **once**. The driver alternates the two engines,
times each on the main thread, and checks identical reports. A separate
pass records successes too and compares the bits of every mean and
step charge. The large case needs space for two open maps.

```sh
../before/.venv/bin/lox compile bench/width/rules/odd_width.py --out target/width/odd_width.wasm
for map in row row-cheap park park-cheap solo solo-cheap large large-cheap
do
    runs=9
    case "$map" in large*) runs=3 ;; esac
    node bench/width/page.mjs ../before/page/engine.wasm page/engine.wasm "$map" "$runs"
done
```
