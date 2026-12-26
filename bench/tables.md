# Opening a map from tables

The first working reader checked each column and then made Python dictionaries for `Map.of_rows`. With a million lines of 24 vertices this took 41.67 seconds and 8,768 MiB in one run. Opening prepared rows alone took 19.55 seconds and 8,594 MiB. That made it worth trying the engine's existing `Batch` interface in [a separate change](../python/src/columns.rs).

## What changed

The [reader](../loxodrome/src/loxodrome/ext/tables.py) keeps coordinate arrays and row offsets, validates properties and passes typed columns to Python's native module. The binding copies the buffers into batches and runs the same shape and link checks as the row reader. The engine owns its data after opening. No Arrow dependency enters Rust, the rule language or other hosts.

In the comparison below, **each cell gives seconds / peak MiB**. Both numbers are medians of three fresh processes. Each map has one kind, an id and seat count per line and either 2 or 24 XY vertices. The coordinates of the invented beams and their ids vary. The reader checks integer ids, a numeric property and a missing text property. The clock stops after opening and connecting, before judging. The benchmark checks row count, problems, ids, vertex counts, the final position and seat counts on sampled rows.

| Lines | Vertices each | Ready rows → JSON | GeoArrow → rows → JSON | GeoArrow → batches |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 2 | 0.0026 / 17 | 0.0100 / 120 | 0.0039 / 117 |
| 1,000 | 24 | 0.0119 / 24 | 0.0367 / 125 | 0.0058 / 120 |
| 100,000 | 2 | 0.5577 / 198 | 1.2677 / 317 | 0.2198 / 190 |
| 100,000 | 24 | 1.5184 / 876 | 3.1595 / 1,067 | 0.4668 / 546 |
| 1,000,000 | 2 | 5.3803 / 1,924 | 11.9643 / 2,097 | 2.8354 / 836 |
| 1,000,000 | 24 | 15.4277 / 8,585 | 35.8004 / 8,733 | 6.5029 / 3,633 |

At one million long lines the batch path took 18% of the time and 42% of the memory of the checked Arrow conversion through JSON. Individual runs ranged from 6.31 to 7.08 seconds for batches and 30.89 to 44.79 seconds through JSON. For a thousand short lines, prepared rows were faster and used much less memory. A caller who already has those rows can keep them.

The table paths both include the same validation and conversion from degrees to integer coordinates. The middle path rebuilds only this fixture's rows from the checked columns to isolate the cost of doing so. Generating the input and one warm-up row are outside the timer. Peak process RSS includes the input, its generation, imports and temporaries. Measurements use native GeoArrow LineString arrays with separated coordinates. WKB decoding, Shapely iteration, disk I/O, rules, and exporting a report have different costs.

## Reproduce

Linux x86-64, four CPU quota, 16 GiB RAM, Python 3.12.14, PyArrow 27.0.0, NumPy 2.5.5 and the pinned Rust nightly in release mode. Run [the benchmark](tables.py) from the repository root. Switch the order of the three methods between passes.

```bash
uv sync --locked --all-packages --all-extras
(cd loxodrome && uv run --all-extras maturin develop --release --locked)
for methods in "rows via direct" "direct rows via" "via direct rows"; do
  for lines in 1000 100000 1000000; do
    for vertices in 2 24; do
      for method in $methods; do
        .venv/bin/python -m bench.tables "$method" "$lines" "$vertices"
      done
    done
  done
done
```

## What belongs together

Two working prototypes read the same pair of tables. In one, the call took the tables in a dictionary, another dictionary of null policies by kind, a shared CRS, and a third dictionary of height units by kind. The other put each decision next to the table. Both returned the same rows for a point and a line whose owners used null differently. The second let each owner hand over one object, without coordinating three sets of keys. Only that form is public.

```python
points = Table(posts, crs=4326, nulls={"age_group": "none"})
lines = Table(slides, crs=4326, z="m", nulls={"age_group": "unknown"})
on = open_map(park.schema, post=points, slide=lines)
```

Two readers tried the [guide](../docs/tables.md) independently with one table each. One got both post findings but needed the reason for the measured zero. The other found the steep stretch but had to look ahead for the column name and infer the slope unit. The examples now give those details alongside each result.

Keep one input path for both libraries. Leave reprojection, inferring direction or units, flattening geometry and splitting multipart objects to the owner. A second geometry implementation inside rules would lose portability. A zero-copy Arrow engine would need evidence beyond these runs, particularly for text, links and repeated edits.
