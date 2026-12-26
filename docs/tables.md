# From a table to a finding

Give `open_map` one table per kind. It checks every table before returning a map. Install `loxodrome[arrow]` for Arrow input or output and `loxodrome[shapely]` for columns of Shapely objects. Each works on its own. From a checkout, `uv sync --locked --all-packages --all-extras` installs both.

## Two posts

Run this from the repository root with a table called `posts` and the [invented park](../tests/park/schema.toml). Here the owner says a null age group means the post has no assigned group.

```python
from contextlib import closing
from pathlib import Path
from loxodrome.ext.tables import Table, open_map, to_arrow
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge

park = Use(Path("tests/park"))
points = Table(posts, crs=4326, nulls={"age_group": "none"})
with closing(open_map(park.schema, post=points)) as on:
    with closing(Judge(on.schema, park.rule("post.clear"))) as judge:
        report = to_arrow(judge.all(), geometry=True)
```

For a table to try, run this first. The WKB points are about 11 cm apart.

```python
import struct
import pyarrow as pa

posts = pa.table(
    {
        "id": [10, 20],
        "geometry": [struct.pack("<BIdd", 1, 1, x, 4.0) for x in (120.0, 120.000001)],
        "age_group": [None, "all"],
    }
)
```

`report.to_pylist()` gives two findings. [This rule](../tests/park/rules/post_clear.py) reports zero room when another post lies within 30 cm. The 1,500 mm in the report is the minimum room the rule compares with. To use Shapely alone, supply Python columns as below and replace the last line of the first example with `outcome = judge.all()`. Read `outcome.findings` and `outcome.gaps`.

```python
from shapely import Point

posts = {"id": [10, 20], "geometry": [Point(120, 4), Point(120.000001, 4)], "age_group": [None, "all"]}
```

## A line with heights

Here the owner calls the geometry column `path` and gives heights in metres. Use the imports and `park` above. With both extras installed, try this table or substitute an Arrow table of XYZ lines.

```python
from shapely import LineString

chutes = {"id": [30], "path": [LineString([(120, 4, 2), (120.00001, 4, 0)])]}
lines = Table(chutes, geometry="path", crs=4326, z="m")
with closing(open_map(park.schema, chute=lines)) as on:
    with closing(Judge(on.schema, park.rule("chute.steep"))) as judge:
        report = to_arrow(judge.all(), geometry=True)
```

Look at `report.to_pylist()[0]`. The [rule](../tests/park/rules/chute_steep.py) gives 1,801 mm of fall per metre against a limit of 700. It returns a whole count, so `unit` is empty and `limit_name` says what it counts. The point marks the start of the steepest stretch. `shown` also gives its end.

Combine the tables with `open_map(park.schema, post=points, chute=lines)`. Use the snake_case names of concrete kinds, including those with no geometry. Select the columns you mean to supply. Change the id column with `id="code"`. A bad cell names its source column and **zero-based row across chunks**, for example `chute.path row 2: missing or invalid height`. A bad column declaration applies to the entire table.

Use `lox check FOLDER` to check the examples of your own rules before relying on their results. The examples above run one rule at a time. Keep the results of rules on trial separate.

## What the owner says

The same choices apply to Python columns and Arrow fields. `nulls` and `units` use source names, including any suffix.

| What the owner knows | Supply |
| --- | --- |
| Nobody knows a property anywhere | Leave out the column. Its cells are unknown. |
| Nobody knows this value | Python `None` or Arrow null and `nulls={"depth_mm": "unknown"}`. Reading it can give a gap. |
| There is no value | The same null with `nulls={"depth_mm": "none"}`, for an optional property. A rule can test `is None`. |
| A measured zero | Supply `0`. False and empty text also keep their own values. |
| Links in order, including repeats | Supply a list of ids for several links and one id for a single link. Give only forward links. |
| No links | Supply `[]` for several, or a null marked `"none"` for several or an optional single link. An unknown list takes a null marked `"unknown"`. A schema can still require a minimum count. |
| No things of a kind | Supply an empty table with the named columns. Omit the table if nobody knows. This matters when following reverse links. |
| No heights were measured | Supply XY and omit `z`. A request for height gives a gap. An actual height of zero needs XYZ and a zero. |

A present column of nulls needs a policy even if every cell is null. Every null in one column must mean the same thing. If one source mixes both meanings, separate them before import or use [individual rows](../README.md) with omitted keys for unknown and explicit null for none. The engine treats a property omitted from every row of a supplied kind as unknown on those rows. Its `not_in_data` counts refer to missing kinds.

* **Ids** are unique across the map. Use printable ASCII without spaces, 1 to 64 characters. Whole numbers become decimal text, also in links. Thus integer `2` and text `"2"` collide and `"02"` stays distinct. Floats and booleans cannot be ids. A link to an absent id can give `missing_thing`. A link to a known thing of the wrong kind fails on import.
* **Units** come from a name such as `depth_mm`, Arrow field metadata `{"unit": "mm"}` on `depth`, or `units={"depth": "mm"}`. Declarations must agree. The schema's display unit is no default for input. Old property names work. Two names for one property fail. Whole counts in the smallest unit avoid binary rounding surprises.
* **Positions** are x longitude then y latitude in WGS84 degrees, including for EPSG:4326. Supply `crs=4326` or `crs="OGC:CRS84"` for unlabelled data. Transform projected coordinates first. Setting a label does no transformation. Coordinates round to billionths of a degree and heights to signed 32-bit millimetres, half away from zero. Longitude +180 becomes −180 and at a pole longitude becomes zero.
* **Shapes** are one point, one line in drawing order, or one polygon with a single closed ring. The engine closes the area itself, so the repeated closing position comes off once. Each position must lie within 20 km of the first. Empty, multipart, holed and measured (M) geometries fail. Declare `z="m"` or `z="mm"` to require finite heights at **every** vertex, including ring closure. This catches a dropped dimension when you expect XYZ. A plausible axis swap, an incorrect declaration, a previously flattened XY source, or a line drawn backwards can still look valid. Check a known position and the intended start before judging.

## Arrow and map programs

Pass a PyArrow table or record batch. A labelled GeoArrow table with no ambiguous nulls can go straight into `open_map(park.schema, post=posts)`. Large strings, dictionary values, list and large-list links and different chunk boundaries are supported. For GeoPandas or Polars use their Arrow export, for example `Table(frame.to_arrow(index=False))` for a GeoDataFrame or `Table(frame.to_arrow(), crs=4326)` for a Polars frame holding WKB. Neither frame library is required.

The reader accepts [GeoArrow](https://geoarrow.org/extension-types.html) WKB and native point, linestring and polygon fields with separated or interleaved double coordinates. It reads registered extensions and ordinary Arrow fields carrying extension metadata. Plain binary or large binary is WKB. Both byte orders, ISO XYZ and the common extended Z flag work. Embedded SRIDs and non-planar edge declarations are rejected. For [GeoParquet 1.x](https://geoparquet.org/releases/v1.1.0/), use `pyarrow.parquet.read_table(path)` and keep the schema metadata. An omitted CRS there means CRS84. Explicit null means unknown and needs the owner's declaration. A projected declaration cannot be overridden.

`to_arrow(outcome)` keeps the same fields even for an empty result. Filter `status` for `finding`, `gap` or `not_in_data`. Findings keep their key, subjects, measurement, limit, exceptions, severity, coordinates and named places. Gaps keep the subject, reason and detail. Counts keep the rule and missing column. With `geometry=True` only a finding gets a WKB point. The GeoArrow field and GeoParquet metadata both identify its CRS. Save it with the ordinary Arrow writer.

```python
import pyarrow.parquet as pq

pq.write_table(report, "report.parquet")
```

## Where a Shapely computation goes

A Python rule compiles to WebAssembly and must give the same answer in hosts that have neither Python nor GEOS. Shapely operations use a plane and may discard heights, and they are outside the rule language. For a Shapely calculation, do it before opening the map, in a suitable projected CRS if it measures distance or area. Declare the result as a property in the schema, supply its column with units and a null policy, and give the engine WGS84 geometry. For a computation that must run inside every host, use an engine measurement or [a measurement module](../README.md#measurements-for-all-three).

[Input examples that fail](../tests/test_tables.py) · [Timings and design choices](../bench/tables.md)
