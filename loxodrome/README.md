# loxodrome

Distances on the Earth, and rules on a map of your own, computed in Rust, for Python.

## Choose a wheel

Use a wheel built from this checkout or a matching wheel from a trusted
builder. Record the source commit and wheel filename with your project.
The older PyPI package covers distances only. The rules need a wheel
that provides the `lox` command.

The project targets CPython 3.10–3.14 on Linux (x86-64 or arm64,
glibc 2.28 or newer) and macOS (Apple silicon). Check the wheel filename
against your operating system, processor and Python.

- `cp312-cp312` needs CPython 3.12. A local build usually matches one
  Python minor version. `cp310-cp310` needs CPython 3.10.
- `cp311-abi3` covers CPython 3.11–3.14 in the project’s test range.
- A local build can require a newer system. For example,
  `manylinux_2_35_x86_64` needs x86-64 Linux with glibc 2.35 or newer.

## Build from source

Skip this step if you have a compatible wheel. A first build takes extra
time. Start at the root of a [source checkout](https://github.com/eddieland/loxodrome-rs/blob/main/README.md)
with uv, rustup and a C compiler.

```bash
cd loxodrome
uv build --wheel --python 3.12 --out-dir dist
```

The wheel is in `loxodrome/dist/` relative to the checkout root. Without
`--out-dir dist`, uv uses `dist/` at the workspace root.

## Start an empty project

Put only the matching `.whl` in an empty folder and run these commands
there with uv. This example uses CPython 3.12. Match the Python minor
version to your wheel. A wheel recipient needs no Rust.

```bash
uv init --bare --python '==3.12.*'
uv add ./*.whl
```

Use the local wheel for now. Only after you confirm that PyPI offers a
compatible wheel for **loxodrome 0.1.0** can you replace the second
command with `uv add loxodrome==0.1.0`.

## Measure a distance

```python
from loxodrome import Point, geodesic_with_bearings, hausdorff

origin = Point(0.0, 0.0)  # latitude and longitude in degrees
east = Point(0.0, 1.0)

result = geodesic_with_bearings(origin, east)
print(result.distance_m, result.initial_bearing_deg, result.final_bearing_deg)

witness = hausdorff([origin], [east])
print(witness.distance_m, witness.a_to_b.origin_index, witness.a_to_b.candidate_index)
```

## What it measures

- **On a sphere**, `geodesic_distance`: quick, and up to about half a percent off.
- **On an ellipsoid**, `geodesic_distance_on_ellipsoid`: WGS84, or one of your own. Take it when that half percent matters.
- **Straight through space**, `geodesic_distance_3d`: between points with a height, `Point3D`.
- **Bearings**: the direction in which the shortest way starts and ends.
- **Hausdorff distance**: how far two sets of points are apart at most, and which two points decide it. The directed one asks how far A is from being covered by B, the symmetric one takes the larger of both ways. The clipped ones look only at a part of the map. Only the points count that you hand over: give a line as `line.densify()`, or the way between its points is missing. `hausdorff_polygon_boundary` does that by itself for two polygons, and gives the distance alone.
- **Areas** of polygons, on the ellipsoid.

Latitude comes first, in degrees, on WGS84. A value out of range raises an error that says which one. Two numbers in the wrong order go unnoticed where both are in range. Nothing is projected.

Bearings lie in `[0, 360)` degrees. Give finite positive ellipsoid axes
in metres, larger first. A negative or non-finite result raises
`InvalidDistanceError` for a single distance or the entire batch.
Give rings nonzero area and keep each hole strictly inside its
exterior. Use finite positive sampling steps or
`None` to turn one off. The sampler names all invalid steps together.
Each part needs a sample for its first point and one for the end of
each nonzero arc. Comparisons sample and clip the first input before
checking the second. A cap error gives the count for the failing input
only. A count within the cap can still exceed available memory.

## Many at once

```bash
uv add 'loxodrome[vectorized]'
```

```python
import numpy as np
from loxodrome import vectorized as vz

origins = vz.points_from_coords(np.array([[0.0, 0.0], [0.0, 0.0]]))
destinations = vz.points_from_coords(np.array([[0.0, 1.0], [1.0, 0.0]]))
print(vz.geodesic_distance_batch(origins, destinations).to_numpy())
```

`points_from_coords`, `points3d_from_coords`, `polylines_from_coords` and `polygons_from_coords` take arrays of NumPy or buffers. `geodesic_distance_batch`, `geodesic_with_bearings_batch`, `geodesic_distance_to_many` and `area_batch` measure them.

## With Shapely

```bash
uv add 'loxodrome[shapely]'
```

```python
from loxodrome import Point
from loxodrome.ext.shapely import from_shapely, to_shapely

there = to_shapely(Point(12.5, -45.0))
back = from_shapely(there)
```

It knows `Point`, `Point3D`, `LineString` and `BoundingBox`. Another kind of geometry raises `TypeError`. A line with heights and a polygon that is no rectangle raise `InvalidGeometryError`.

For a map of things to judge, use [`loxodrome.ext.tables`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/tables.md). Give points, ordered lines or single-ring polygons as Shapely objects or plain coordinates. For a line with optional heights, keep the third slot and use NaN wherever a height is unknown. Install `loxodrome[arrow]` for Arrow tables and for findings and gaps with optional GeoParquet points. For numbering local to a kind use `Table(posts, prefix="P:", crs="OGC:CRS84")`. Links follow the target prefix. Rule gaps and schema findings keep the original kind and id in `sources` even for rejected rows. An unreadable id leaves a null entry. Use the finding's one-based `row`.

For [a nightly park run](https://github.com/eddieland/loxodrome-rs/blob/main/docs/in-and-out.md), `open_map(..., recover=True)` keeps schema findings on the map. `Judge.all(record_passes=True)` keeps each passing comparison key in `outcome.passed`, including emitted targets and replays. By default the attribute is `None`. For JSON use `lox judge . --json --record-passes`. Read `passed` and `tried.passed` separately. A missing key alone gives no verdict about a fix.

## Rules on a map of your own

[Choose a wheel](#choose-a-wheel) and [start an empty project](#start-an-empty-project)
first. Stay in that folder.

```bash
mkdir rules data
```

Write these four files. One kind of thing, one rule and a map are enough. Only build Python files you trust.
The commands import your code. `lox try` and other builds can rewrite your rule to format it and apply lint fixes, including removing unused imports.

`schema.toml`

```toml
name = "park"
version = 2
crs = "OGC:CRS84"

[kind.Tree]
about = "One apple tree in the park."

[kind.Tree.geometry]
holds = "point"
required = true
about = "The base of the trunk."

[kind.Tree.apples]
holds = "whole number"
about = "Apples on this tree."
```

`rules/tree_load.py`

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from kinds import Tree


@rule("tree.load", version=1, limit=AtMost("max_apples"))
def tree_load(tree: Tree) -> Measured:
    """A young tree should carry at most three apples."""
    return Measured(tree.apples)


EXAMPLES = [
    Example("Enough", [draw(Tree, "A", [(0, 0)], apples=3)]),
    Example("Too many", [draw(Tree, "B", [(0, 0)], apples=4)], fails("B", 4, at=(0, 0))),
    Example("Unknown", [draw(Tree, "C", [(0, 0)])], no_verdict("C", "missing_value")),
]
```

`rules/tree_load.toml`

```toml
severity = "warning"
trial = true
max_apples = 3
why = "Protect young branches."
```

`data/rows.json`

```json
{"crs":"OGC:CRS84","tree":[{"id":"A","geometry":[0,0],"apples":3},{"id":"B","geometry":[10000,0],"apples":4},{"id":"C","geometry":[20000,0]}]}
```

Run from this directory. `try` and `judge` generate `kinds.py` beside the schema before the first import.
No Rust, Node, make or source checkout is needed.

```bash
uv run lox try rules/tree_load.py
uv run lox fuzz rules/tree_load.py
uv run lox judge . --map data/rows.json --json
uv run lox explain tree.load/B --map data/rows.json
uv run lox compile rules/tree_load.py
uv run lox profile rules/tree_load.py --map data/rows.json
```

- For [a folder of Python rules](https://github.com/eddieland/loxodrome-rs/blob/main/docs/many-rules.md),
  run `lox compile . --out built` or `lox try . --json`. Check `stopped` in `try` and `judge` for
  sources set aside. Both commands can still report the working rules. Keep ids unique.
- Run `lox upgrade .` for a preview of edits to older examples. Add `--write` to apply them.
- `try` checks the types, formats and lints the source, compiles it, tests the examples and tries the map. Fix
  `wrong` and consider `look`. Write examples by hand first. A finding needs `fails`, a pass needs no third argument.
- [`fuzz`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/fuzz.md) draws small maps from your schema and prints a reduced example when a check fails.
- [`lox watch RULE`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/watch.md) shows changes to examples, findings and gaps on save.
- [`lox explain KEY`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/explain.md) checks one key again in a temporary directory, leaving the source tree unchanged. Use `--html FILE` for an offline drawing.
- [`lox report --map FILE`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/report-file.md) writes a single offline HTML file. Open it to filter findings, switch to a map or print an inspection sheet.
- [`lox report --to louvre`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/louvre.md) also publishes a copy for comments. Install `loxodrome[louvre]` and try `--dry-run` first.
- [`lox replay run.lox`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/keep.md) repeats a judgement saved with `lox judge --map FILE --keep run.lox` or `on.keep("run.lox", judges)`. The file includes the whole map and compiled rules.
- `judge` runs every rule. A passes, B has 4 apples and C has no verdict (`missing_value`). See `tried.findings`
  and `tried.gaps` while `trial = true`. Remove that line when ready to count the findings.
  A finding is a result. A stopped rule appears under `stopped` and makes the command fail unless on trial.
- `compile` writes `target/try/tree_load.wasm` and `target/try/schema.json`. Give both to the
  [JavaScript package](https://github.com/eddieland/loxodrome-rs/tree/main/page) together with the map. Rebuild with matching packages
  if a host refuses the rule's format, engine words or schema.
- `profile` saves timings under `target/profile` and compares with the last run. Use a larger map to draw conclusions.
  Pass `--against clean` to start afresh. `try`, `judge`, `explain` and `profile` take `--map FILE` and `--json`.
  The default map is the first JSON file by name in `data/`. `judge --profile FILE` applies TOML overrides.

### Read and write results

The judge commands return 2 for usage or setup errors, 3 for a refused map, 1 for a rule set aside,
4 for findings and 0 otherwise, in that order. Loaded trials do not affect the status.
A file that fails to build counts as an active stop even if its settings request a trial.
Read the report on stdout with `--json`. A refused map always prints JSON.
Look up each rule’s version and digests in `builds`. Use `lox explain KEY --report run.json` to compare builds.

The engine adds each broken promise once to `findings` with a `schema.` rule,
`key`, `subjects`, `property`, `found`, `expected`, `severity` and `detail`.
A rejected row includes its one-based source `row`. A gap caused by the finding
names its key in `cause`. A usable plan can still be measured after a bad survey.
A refused map has one problem with `fatal: true`. It keeps the code and key, with nulls for unavailable fields. All verdict lists are empty.

Each finding and gap gives `rule`, `key` and a list of `subjects`, including both known ends of a link.
Keep repeated link occurrences. In a finding, `limit.certain` says whether that limit always fails.
`limit.alternatives` lists the other limits that could break.
An emitted target follows `@` in the key. First split off any `#vertex` or `#segment:longitude:latitude` suffix.
Then split at `@` and `/` before applying `urllib.parse.unquote` to each id. A reported `bound` of `lower` or
`upper` means the value is at least or at most `measured` respectively.
A zero divisor gives an `arithmetic` gap on this judgement. Use `square_root(value, thing)` or `logarithm(value, thing)` for checked math. A bare `ValueError` stops the interpreted rule.
To decline a measurement explicitly, import `NoVerdict` and raise `NoVerdict("cannot_measure", tree)`.
Expect `no_verdict("B", "cannot_measure")` in an example. A gap never counts as a pass.

When checking several neighbours, import `emit` and call `emit(other, Measured(value).at(place))`.
Finish with `return Measured.nothing()`. Each value meets the same limit independently.
Use `emit(other, lambda: Measured(read(other)).at(place))` to keep an unanswered read on that neighbour's key.
With two crossings, pass each distinct place on the judged thing as a third argument after the lambda.
A missing answer outside the lambda still ends this call. Use `run.knows_height(place)` to probe a survey.

A longest walk can already exceed a limit even when one branch is unknown.
Return `Measured(longest).lower_bound("missing_link", branch)` to let the engine decide.
Use `upper_bound` when the rest can only lower the value. Declare `horizon=4` if you stop at four levels.
Use `frame.written(Frame.posts)` to count every entry, even if a post is absent. The frame stays
available. Following the list on a complete map gives a gap with the source property's schema finding as its cause.
If the missing post could be outside the survey, the gap gives `outside_coverage` about `post` instead.
For a symmetric pair, guard `emit` with `if post.precedes(other)`. The earlier end owns the pair.
Selecting only the later end with `Judge.some` or `Judge.again` gives an `owner_not_selected` gap.
See the [park examples](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md).

### Change the example

- For a [survey window](https://github.com/eddieland/loxodrome-rs/blob/main/docs/coverage.md), give a `covers` header with a shell in longitude and latitude nanodegrees. See `loxodrome.rules.run.Covers` for table overrides and incoming link bounds. A search or reverse read beyond that extent gives `outside_coverage`.
- Use the kind's snake_case name as the map key. For `AppleTree` use `apple_tree`. Each id is unique. Give `geometry` a position in
  **longitude, latitude**, in units of 10⁻⁹ degrees. In `draw`, use **east, north** in meters.
  Leave out a property whose value you do not know. An undeclared name rejects its row. `null` means a known absence for properties with `may_be_none = true`.
- Use `holds = "line"` on a geometry property for a path with two or more positions. To test its length, import `Length` and `mm`
  from `loxodrome.rules`, use `AtMost("max_length_mm", Length)`, `return Measured(path.geometry.length())` and
  `fails("B", mm(1001), at=(0, 0))` for a 1.001 m example. In TOML write `max_length_mm = 1000`, a whole
  number in the unit named by the limit. A finding points at the first vertex unless you set another place
  with `.at(...)` on the measurement. Include a failing example one unit beyond the limit. A larger violation
  alone could still fail if someone changed the limit by one.
- Use `AtLeast` for a minimum. Give every rule a distinct id and a Python docstring. Each file defines one
  rule and has a TOML file with the same stem. Keep a rule's version separate from the schema version.
- `uv run lox check .` checks types, compiles and tests examples in Python and WebAssembly.
  The compiler accepts a subset of Python. Keep the measuring function simple, without dictionaries, and put test data in `EXAMPLES`.
  For a subfolder `yard` run `lox judge yard` from its parent and write `from yard.kinds import Tree`.
- Building Rust and TypeScript sources, custom Rust measurements and the map viewer needs
  [the checkout](https://github.com/eddieland/loxodrome-rs#readme). A compiled measurement goes in `measures/`.

## State

The names here can change until version 1.0.
