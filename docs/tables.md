# From a table to a finding

Give `open_map` one table per kind. It checks every table before returning a map. Install `loxodrome[arrow]` for Arrow input or output and `loxodrome[shapely]` for columns of Shapely objects. This example uses both. Run this in a Python virtual environment.

```bash
python -m pip install 'loxodrome[arrow,shapely]'
```

`loxodrome.ext.tables` accepts points, ordered lines and single-ring polygons
as Shapely objects or plain coordinates. For [unknown heights](#when-the-first-height-is-unknown),
keep the third slot and use NaN. If ids [start over in each table](#when-each-table-starts-at-1),
use a prefix such as `Table(posts, prefix="P:", crs="OGC:CRS84")`.
See [rejected rows](#keep-the-other-rows) and [GeoParquet output](#arrow-and-map-programs).

For [a nightly park run](in-and-out.md), `open_map(..., recover=True)` keeps schema findings on the map. `Judge.all(record_passes=True)` keeps each passing comparison key in `outcome.passed`, including emitted targets and replays. By default the attribute is `None`. For JSON use `lox judge . --json --record-passes`. Read `passed` and `tried.passed` separately. A missing key alone gives no verdict about a fix.

## Set up the example

In a new folder, create these files and run the examples from that folder. Use `lox check .` to check the rules against their examples.

`schema.toml`

```toml
name = "table_park"
version = 2
crs = "OGC:CRS84"

[kind.Post]
about = "A post that stands in the ground."

[kind.Post.geometry]
holds = "point"
required = true
about = "The foot of the post."

[kind.Post.age_group]
choice = ["all", "toddlers"]
may_be_none = true
about = "Who the post is made for."

[kind.Chute]
about = "A way down, drawn from the top."

[kind.Chute.geometry]
holds = "line_maybe_z"
required = true
unit = "mm"
datum = "park-bench-1"
about = "The surface of the slide."
```

`rules/post_clear.py`

```python
from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, near, rule

from kinds import Post


@rule(
    "post.clear",
    version=1,
    severity="error",
    limit=AtLeast("min_room_mm", Length, value=1500, why="Leave room to run past a post."),
    reach=mm(300),
)
def post_clear(post: Post) -> Measured:
    """Flag a neighbour within 300 mm. Zero marks a close pair."""
    place = post.place()
    if len(near(Post, place, mm(300))) > 1:
        return Measured(mm(0)).at(place)
    return Measured.nothing()


EXAMPLES = [
    Example(
        "Two nearby posts",
        [draw(Post, "P", geometry=[0, 0]), draw(Post, "Q", geometry=[0.1, 0])],
        fails("P", mm(0), at=(0, 0)),
        fails("Q", mm(0), at=(0.1, 0)),
    )
]
```

`rules/chute_steep.py`

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, mm, rule

from kinds import Chute


@rule(
    "chute.steep",
    version=1,
    severity="warning",
    limit=AtMost("max_fall_mm_for_each_m", value=700, why="Children reach the end sitting."),
)
def chute_steep(chute: Chute) -> Measured:
    """Measure the steepest stretch from one drawn place to the next."""
    places = chute.places()
    worst = -1
    at, to = places[0], places[0]
    for start, end in zip(places, places[1:]):
        fall = abs(chute.geometry.height_at(end) - chute.geometry.height_at(start))
        slope = round(fall.part_of(max(start.distance_to(end), mm(1))) * 1000)
        if slope > worst:
            worst, at, to = slope, start, end
    return Measured(worst).at(at).show(to=to)


EXAMPLES = [
    Example(
        "A fall of 2 m over 2 m",
        [draw(Chute, "C", geometry=[[0, 0, 2000], [2, 0, 0]])],
        fails("C", 1000, at=(0, 0), to=(2, 0)),
    )
]
```

## When each table starts at 1

Use `Table(posts, prefix="P:", crs="OGC:CRS84")` and `Table(slides, prefix="S:", crs="OGC:CRS84")`.
Leave source ids and links alone. Slide 5 becomes `S:5` and its `posts = [5]` leads to `P:5`.
A prefix is literal and counts towards the 64-character limit. For a link to a base kind, exactly one compatible table must have that source id. Two matches are ambiguous. Use the map ids for later row edits, settings that name things and [a choice of rows to judge](results.md#judge-only-some-rows), as in `judge.some({"post": ["P:5"]})`.

Findings and gaps have `sources` in the same order as `subjects`, including repeats. For those two rows Python gives `[{"kind": "slide", "id": 5}, {"kind": "post", "id": 5}]`. Arrow stores each id as text with an `integer` flag to preserve both large numbers and strings such as `"05"`. An id with no source row, such as a missing link target, leaves a null in its place.

## Two posts

Start with two WKB points about 11 cm apart. Here the owner says a null age group means the post has no assigned group.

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

```python
from contextlib import closing
from pathlib import Path

from loxodrome.ext.tables import Table, open_map, to_arrow
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge

park = Use(Path("."))
points = Table(posts, crs="OGC:CRS84", nulls={"age_group": "none"})
with closing(open_map(park.schema, post=points)) as on:
    with closing(Judge(on.schema, park.rule("post.clear"))) as judge:
        report = to_arrow(judge.all(), geometry=True)
```

To [judge again without the original tables](keep.md#from-an-open-map), call `on.keep("run.lox", [judge])` inside the block. Later, `lox replay run.lox` needs only the base package.

`report.to_pylist()` gives two findings. **The zero is a flag.**
The rule searches within 300 mm of each post. When it finds a neighbour,
it returns a fixed zero to trigger a finding against the 1,500 mm limit.
The actual separation here is about 110 mm. The rule never returns that distance.
At one metre the search misses the other post. `Measured.nothing()` then
produces no comparison and no passing key. This example cannot establish
1,500 mm of clearance.

To use Shapely alone, supply Python columns as below before running the judgement. Replace `report = to_arrow(judge.all(), geometry=True)` with `outcome = judge.all()` and read `outcome.findings` and `outcome.gaps`.

```python
from shapely import Point

posts = {"id": [10, 20], "geometry": [Point(120, 4), Point(120.000001, 4)], "age_group": [None, "all"]}
```

## A line with heights

Here the owner calls the geometry column `path` and gives heights in metres. Use the imports and `park` above. With both extras installed, try this table or substitute an Arrow table of XYZ lines.

```python
from shapely import LineString

chutes = {"id": [30], "path": [LineString([(120, 4, 2), (120.00001, 4, 0)])]}
lines = Table(chutes, geometry="path", crs="OGC:CRS84", z="m")
with closing(open_map(park.schema, chute=lines)) as on:
    with closing(Judge(on.schema, park.rule("chute.steep"))) as judge:
        report = to_arrow(judge.all(), geometry=True)
```

Look at `report.to_pylist()[0]`. The rule gives 1,801 mm of fall per metre against a limit of 700. It returns a whole count, so `unit` is empty and `limit_name` says what it counts. The point marks the start of the steepest stretch. `shown` also gives its end.

Combine the tables with `open_map(park.schema, post=points, chute=lines)`. Use the snake_case names of concrete kinds, including those with no geometry. Select the columns you mean to supply. Change the id column with `id="code"`. A bad cell names its source column and **zero-based row across chunks**, for example `chute.path row 2: missing or invalid height`. A bad column declaration applies to the entire table.

Use `lox check FOLDER` to check the examples of your own rules before relying on their results. The examples above run one rule at a time. Keep the results of rules on trial separate.

## When a drawing is missing

For an unsurveyed bench, give Python `None` or Arrow null for the whole
drawing. A scalar NaN in a Python geometry column also means missing,
as in a GeoSeries. For a whole unsurveyed table leave out the geometry
column. Give a CRS whenever you supply the column, even for all nulls.
In JSON omit the field or write `null`. JSON has no NaN.

In tables a null drawing means the location is unknown. You can state it explicitly with
`nulls={"geometry": "unknown"}`, using the source name if it differs.
Omit the policy when you omit the column. A policy of `"none"` would
claim a known absence that a packed table cannot express. A JSON row
can express that distinction on the named property. See
[optional drawings](geometry.md#optional-drawings). An unlocated neighbour
can be inside any search. A finding still stands, but a pass becomes a
gap naming one unlocated id. Use `near_drawn` for the drawn subset.

| Input | Strict tables | With `recover=True` |
| --- | --- | --- |
| Missing optional drawing | Keep the row | Keep the row |
| Missing required drawing | Refuse the map | `schema.geometry` and linked rule gaps |
| Empty or malformed drawing, even if optional | Refuse the map | `schema.geometry` and linked rule gaps |
| Unmeasured Z on `line_maybe_z` | Keep the plan | Keep the plan |
| Unmeasured Z on `line_z` | Refuse the map | Keep the plan with `schema.height` |

A rule can judge whether a bench is broken without knowing its position.
A rule that needs the position can call `bench.place()` directly. A missing
drawing gives a gap. Use `is_drawn(bench)` when another fact can answer.
Use `.at(spot)` to give a finding an explicit pin. Without one, a missing
optional drawing on the judged thing gives a gap naming that drawing.
When no kind in the key declares geometry, the finding has `no_place: true`.
Both answers keep named witnesses in `shown`. Never substitute the origin. `POINT EMPTY` supplies a point with no usable position.
Treating it as missing would hide a faulty drawing. The same holds for
an empty line or polygon, a null vertex or a nonfinite X or Y.

## When the first height is unknown

On `line_maybe_z`, NaN means the height was not measured. It can come first,
last or anywhere in between. A measured zero stays zero. A `line_z` needs
a measurement at every vertex.

Older Shapely builds with GEOS before 3.12 can report XY when the first
height is NaN. Give the reader the original shape or GeoDataFrame.
It can still read later measurements. Saving the shape as WKB first can
lose every height. The reader cannot restore heights missing from the file.

Those builds cannot tell a line with all heights unknown from a line
without Z. If you declare `z`, the reader refuses an XY line. With
`recover=True` look for `schema.height`. Use the original XYZ coordinates
or give [rows](in-and-out.md) with `null` for each unknown height.
If the source is XY throughout, omit `z`.

For plain coordinates install `loxodrome[vectorized]` for NumPy.
Give one pair for a point, a sequence of positions for a line or one
closed ring for a polygon. Only lines can carry heights in a map.
Here both heights are unknown. Replace the second NaN with `900` for
a measured end 900 mm above the datum.

```python
import math

path = [(0, 0, math.nan), (0.00002, 0, math.nan)]
lines = Table({"id": [30], "geometry": [path]}, crs="OGC:CRS84", z="mm")
with closing(open_map(park.schema, chute=lines)) as on:
    assert not on.findings
```

## Keep the other rows

The default is strict. For a [nightly run](in-and-out.md) use
`open_map(park.schema, recover=True, post=points, chute=lines)`. Read
`on.findings` once for the map and each judge's findings and gaps separately.
Follow `gap["cause"]` to the [schema finding](results.md#schema-problems)
with that key. Its `row` is **one-based in the source table**, across chunks.
Even a rejected row keeps its original kind and id in `sources` on the schema finding and on rule gaps naming it. Rows sharing an id each have their own finding. A gap for a written link names the row that supplied it. An unreadable id leaves a null entry and the finding keeps its `row`.
The strict adapter's error messages use zero-based indices.

Recovery builds JSON rows in memory and sends all kinds through one edit.
This costs a copy. It keeps each occurrence, even one that cannot be drawn,
so missing targets and searches see the same evidence as on a JSON map.
An undecodable shape becomes an invalid plan. A readable plan with a bad
height remains measurable in two dimensions. Bad declarations such as
conflicting units, an unknown column, missing null policy, incompatible
Arrow storage, different column lengths or a missing CRS still stop import.

## What survives a column load

A map with no ids can already describe a survey. For example, an empty
`net` table says there are no nets in the area covered. A later load of
slides and posts keeps both that answer and the survey boundary.

`core.load_tables` refuses a populated map before asking for tables.
It also refuses a piece of a map, even one without rows. The manifest names
the rows of a piece, and a load cannot say which of them got lost.
It checks table names, ids and property columns before copying coordinates.
It then works on a private copy of the selected map's columns, including
everything the map already knows without rows. It converts one table's
coordinates at a time. Only a complete load replaces the columns.
A bad row that produces a schema finding is part of that completed load.

`open_map` builds a new map. In strict mode it checks the rows, links
and survey window before selecting it. It converts Arrow drawings up to
8,192 rows at a time and releases each buffer before asking for the next.
The source table, ids and property columns remain in memory. A single
long line still needs room for all its vertices. Recovery builds one JSON
edit to keep the evidence from rejected rows. If either mode refuses the
map, the previous selection, readings and matched exceptions remain available.

| What [Map and Columns](../engine/src/map.rs) hold | What a successful load does |
| --- | --- |
| Shared storage (`data`), `schema` and numbered `layout` | Keeps the same map and numbering. A live loan prevents a write. |
| Name pools (`ids`, `texts`) and submission number (`edit`) | Keeps text numbers and the submission number. Adds ids for rows and link targets. An existing id, even for a rejected row, prevents a second load. |
| `tables`, each with a supplied flag (`is_told`), things, plans and property columns | Keeps supplied empty tables. Fills the new numeric, text and forward link columns and rebuilds reverse links. |
| `kinds`, `rows` and original row numbers (`source_rows`) | Records where each thing went, including source numbers after skipped rows. |
| Original id types and prefixes (`table_ids`) and supplied fields (`table_columns`) | Records sources for the tables just loaded. Keeps declarations for other tables. |
| Drawing offsets and counts (`first`, `count`), grid `positions`, Earth-centred coordinates (`ecef`), plans and `lines` | Stores geometry properties, lengths, height offsets, samples, missing heights and survey findings. |
| Survey `window` | Keeps the original claim, common outline, per-kind overrides and bounds on incoming links. |
| Rejected rows (`omitted`) | Records each kind, id, outline, links, missing or bad targets, finding, source and any repair. |
| Absent destinations (`missing_targets`) and incomplete reverse links (`incomplete`) | Checks targets after all rows arrive. A previously empty destination can establish a missing target. |
| Answers from the whole map on a checked piece (`piece_columns`, incoming evidence in `incomplete` and lost rows in `delivery`) | A piece takes no load. Each copy for a reader keeps them. |
| Spatial index (`tree`), nearest projection (`projected`) and temporary lines (`made`) | Invalidates geometry caches when storing rows and retires temporary lines. |

The [session](../engine/src/session.rs) keeps the map slots and selection
(`maps`, `open`). One successful write advances `revision` and `map_epoch`
once. It clears current readings (`call`) and retires views, profiles
(`along`), places, lists, search prefixes and reasons (`why` points to the
last unclaimed reason). Handle counters, including `made`, prevent reuse.
The session also keeps its comparison log (`comparisons`) and active
and suspended judgements (`active`, `parents`).

A refused load leaves those readings and counters alone. Even if it fails
on another map, selecting the judged map again gives the same matched
exceptions in `Judge.notes()` without another judgement. The
[column tests](../tests/test_table_batches.py) check verdicts and sources.
The [engine tests](../engine/src/tests.rs) also check the state that a
snapshot leaves out, including the reader’s temporary handles.

## What a native host refuses

`open_map` checks its columns in Python. A host that fills typed batches
itself, with `core.load_tables` in Python or `Map::add` and
`Session::load_tables` in Rust, gets these refusals from the engine. Each
names the table, the row and what it found, except for a whole number with
`required = true`. There a cell that is a fraction, too large, unknown or
absent, or a column left out, gives only the property, such as
`seats: requires a whole number in every row`. Rows count from 1, for a
whole load across all batches of their table. The map stays as it was.

| In a batch | Refused |
| --- | --- |
| A whole number, a quantity in base units or a yes or no cell | A fraction, such as 2.5. Give 1 for yes and 0 for no. |
| Any number | A magnitude of 2⁵³ or more. |
| An id, in Python | One marked as an integer without decimal digits after its prefix, or one shorter than its prefix. |

Use NaN for an unknown number and infinity for a known absence. A plain
decimal keeps its fraction. Batches of one table must also agree on the
length of the id prefix. `core.open_tables` and `core.table_sources` check
ids in the same way.

## What the owner says

The same choices apply to Python columns and Arrow fields. Give Python columns in row order and with the same length. `nulls` and `units` use source names, including any suffix.

| What the owner knows | Supply |
| --- | --- |
| Nobody knows a property anywhere | Leave out the column. Its cells are unknown. |
| Nobody knows this value | Python `None` or Arrow null and `nulls={"depth_mm": "unknown"}`. Reading it can give a gap. |
| There is no value | The same null with `nulls={"depth_mm": "none"}`, for an optional property. A rule can test `is None`. |
| A measured zero | Supply `0`. False and empty text also keep their own values. |
| Links in order, including repeats | Supply a list of ids for several links and one id for a single link. Give only forward links. |
| No links | Supply `[]` for several, or a null marked `"none"` for several or an optional single link. An unknown list takes a null marked `"unknown"`. A schema can still require a minimum count. |
| No things of a kind | Supply an empty table with the named columns. Omit the table if nobody knows. Both forward and reverse reads can depend on this table. |
| A height was not measured | On `line_maybe_z` use NaN in the Z slot, as in `LineString([(0, 0, 900), (0.00002, 0, math.nan)])` with `z="mm"`. This means the same as `null` in a row. Zero is a measurement. |
| No heights were measured | Use NaN at every vertex, or supply XY and omit `z` for the whole table. A request for a missing height gives a gap. |

Except for geometry, a present column of nulls needs a policy even if every cell is null. Every null in one column must mean the same thing. If one source mixes both meanings, separate them before import or use [individual rows](../README.md) with omitted keys for unknown and explicit null for none. The engine treats a property omitted from every row of a supplied kind as unknown on those rows. Its `not_in_data` counts refer to missing kinds.

* **Ids** are unique across the map. Use printable ASCII without spaces, 1 to 64 characters. Whole numbers become decimal text under the same length limit, also in links. Thus integer `2` and text `"2"` collide and `"02"` stays distinct. Floats and booleans cannot be ids. A wrong-kind target or a target missing from a complete map fails strict import. With [recovery](#keep-the-other-rows) a wrong kind rejects the source. A missing target leaves the source available. A target missing from a complete map gives a schema finding on the property. In both modes an absent target gives `missing_table` if a possible destination table was omitted. With all tables supplied, an absent target that could be outside the survey gives `outside_coverage` on a dependent read and no schema finding. Both modes apply table prefixes to ids and links. An absent id takes the target table's prefix when unambiguous. Several possible prefixes with no matching row stop import.
* **Whole number columns** can hold integers or floating values in Python, NumPy and Arrow. Every supplied count must be finite, whole and strictly between −2^53 and 2^53. For example, `2.0` seats is valid and `2.5` is an error. Keep ids in text or integer columns so their digits survive conversion.
* **Units** come from a name such as `depth_mm`, Arrow field metadata `{"unit": "mm"}` on `depth`, or `units={"depth": "mm"}`. Declarations must agree. Use the current property name. The schema's display unit is no default for input. Two names for one property fail. Whole counts in the smallest unit avoid binary rounding surprises.
* **Survey window**. Pass `covers={"shell": corners}` to `open_map` alongside the named tables, including with `recover=True`. Give `corners` as longitude and latitude in **integer nanodegrees**, even when the table itself uses degrees. For per-table outlines, incoming links and the host guarantee see [map coverage](../contract.md#map-coverage).
* **Positions** are x longitude then y latitude in WGS84 degrees. Supply `crs="OGC:CRS84"` for unlabelled data. Transform projected coordinates first. Setting a label does no transformation. Coordinates round to increments of 0.000000001 degrees, half away from zero. Longitude +180 becomes −180 and at a pole longitude becomes zero.
* **Shapes** are one point, one line in drawing order, or one polygon with a single closed ring. The engine closes the area itself, so the repeated closing position comes off once. Each position must lie within 20 km of the first. Empty, multipart and holed geometries fail. The reader rejects an M dimension when it can see it. Shapely 2.1 or newer with GEOS 3.12 or newer exposes M. Earlier versions can already have turned `POINT M` into `POINT Z` before import. A plausible axis swap, an incorrect declaration, or a line drawn backwards can still look valid. Check a known position and the intended start before judging.
* **Heights**. Declare `z="m"` or `z="mm"` for XYZ. Each height must convert exactly to a whole number in the schema's survey unit, within the signed 32-bit millimetre range. For example, `1.5` m fits a millimetre survey, while `1500` mm cannot supply whole metres. Use a finer survey unit or round before import. A boolean cannot supply a height. Strict import refuses the row. Recovery keeps its plan with a `schema.height` finding. Shapely, WKB and native GeoArrow (including GeoPandas exports) use the same NaN convention. Keep the Z dimension even on an entirely unmeasured line in an XYZ table. Arrow null coordinates, infinite heights and non-finite X or Y are errors. `line_z` needs a finite height at every vertex.

## Arrow and map programs

Without `nanoarrow`, the reader cannot detect a repeated `crs` in a C stream once PyArrow has decoded a registered GeoArrow extension.

Pass a PyArrow table or record batch. A labelled GeoArrow table with no ambiguous nulls can go straight into `open_map(park.schema, post=posts)`. Large strings, dictionary values, list and large-list links and different chunk boundaries are supported. For GeoPandas or Polars use their Arrow export, for example `Table(frame.to_arrow(index=False))` for a GeoDataFrame or `Table(frame.to_arrow(), crs="OGC:CRS84")` for a Polars frame holding WKB. Neither frame library is required.

The reader accepts [GeoArrow](https://geoarrow.org/extension-types.html) WKB and native point, linestring and polygon fields with separated or interleaved double coordinates. It reads registered extensions and ordinary Arrow fields carrying extension metadata. Plain binary or large binary is WKB. Both byte orders, ISO XYZ and the common extended Z flag work. Embedded SRIDs and non-planar edge declarations are rejected. For [GeoParquet 1.x](https://geoparquet.org/releases/v1.1.0/), use `pyarrow.parquet.read_table(path)` and keep the schema metadata. Declare CRS84 explicitly in the metadata or on `Table`. A null or missing CRS alone cannot identify the axes. A projected declaration cannot be overridden.

For [incoming links](geometry.md#which-row-came-first), keep the source
row sequence when reading batches. Splitting a table into row groups
keeps the same answer if you supply them in the same order. Reading
them in a different order can change a rule's first source.

To include schema findings once, add `outcome.findings.extend(on.findings)` before export. Arrow keeps their one-based `row` and original `sources`. A finding without a trusted position has null coordinates and geometry. Only a finding whose key needs no pin has `no_place` set to true. For an unavailable position that column stays null.
`to_arrow(outcome)` keeps the same fields even for an empty result. Filter `status` for `finding`, `gap` or `not_in_data`. Read `key` and the list of `subjects` from both findings and gaps, including both known ends of a link. A separate measurement for each neighbour gives a row for each failing neighbour. Keep repeated links. Findings include the measurement, limit, exceptions, severity, coordinates and named places. Gaps keep their `reason`, `about` and `cause`. For a finding, `limit_certain` says whether the named limit always breaks and `limit_alternatives` lists the other possible breaches. A gap has null measurement and geometry, even when the reason is `arithmetic` or `cannot_measure`. Counts keep the rule and missing column. With `geometry=True` a finding with a position gets a WKB point. The GeoArrow field and GeoParquet metadata both identify its CRS. Save it with the ordinary Arrow writer.

The Arrow column `measured` uses double precision so an exact reading keeps
its fraction. The new `comparison` column follows [the JSON report](results.md).
Both fields have the same types even in a file with only rounded readings.

```python
import pyarrow.parquet as pq

pq.write_table(report, "report.parquet")
```

## Where a Shapely computation goes

A Python rule compiles to WebAssembly and must give the same answer in hosts that have neither Python nor GEOS. Shapely operations use a plane and may discard heights, and they are outside the rule language. For a Shapely calculation, do it before opening the map, in a suitable projected CRS if it measures distance or area. Declare the result as a property in the schema, supply its column with units and a null policy, and give the engine WGS84 geometry. For a computation that must run inside every host, use an engine measurement or [a measurement module](geometry.md#measurements-for-all-three).

[Input examples that fail](../tests/test_tables.py) · [Timings and design choices](../bench/tables.md)

## Packed snapshots for the native judge

For repeated full runs from a typed source, `lox-judge --packed` reads
one file directly into map columns. See the [example exporter](../bench/full_size/packed.py)
and [large map guide](large-maps.md). This is a strict, global CRS84
snapshot. Supply complete tables and forward links. Omit a table only
when unknown. Use ordinary JSON for windows, edits and recovering bad
cells. Truncated frames, duplicate ids or malformed values refuse the
whole file. Link resolution and reverse coverage still belong to the
engine.

All integers and IEEE doubles are little-endian. A string is a u32 byte
count then that many UTF-8 bytes. Ids and link targets obey the usual id
rules. Use this order.

1. Write the eight ASCII bytes `LOXROW1\n` (the last is LF) and the 16
   ASCII hex digits of the layout digest.
2. Write a u32 frame byte count (at most 8 MiB), a u8 concrete kind
   number and zero to 8,192 complete rows. The count includes the kind.
   Repeat for more rows or other kinds. A frame with only the kind
   supplies an empty table. Keep each table in source order.
3. Each row starts with its id string. Visit inherited and local fields
   together by increasing layout property number, skipping reverse links.
   For geometry write a u32 vertex count and i64 pairs (longitude,
   latitude) in nanodegrees. Use zero vertices only for an absent optional
   drawing. Add an i64 height **in micrometres** to each surveyed vertex.
   Use i64 minimum for an unmeasured optional sample.
4. Every other field has a u8 tag. Zero is unknown. One means explicitly
   empty for an optional value or a list. Two introduces a value. A link
   is a u32 count followed by that many id strings (one for a single
   link). A required forward link with tag zero, or a required list with
   no ids, gives `schema.required_link` on that row. A text is a string.
   All numbers use f64, including flags (0 or 1), whole numbers and quantities (whole base units). Apply the
   [contract's rounding](../contract.md) at export.
5. End with a zero u32 count and immediate EOF. Never concatenate snapshots.

To [keep a packed input](keep.md#packed-maps-and-workers), use
`lox judge --packed --map map.lox --keep run.lox`. Give the resulting
run to replay or to the Arrow exporter below.

## Export a kept map

```python
from loxodrome.ext.tables import kept_to_arrow

tables = kept_to_arrow("run.lox")
posts = tables["post"]
```

This reads a [kept run](keep.md) with the Arrow extra and runs no modules.
Each supplied table, including an empty one, has its own entry. A refused map
has no tables to export. Drawings use integer nanodegrees and heights in
micrometres. Quantities use the engine's smallest units. A null whose field
appears in the row's `@known` list means explicitly none. Other nulls mean
unknown. Use `@row` for the one-based occurrence and `@source` for the prefix,
original id as text and integer flag. Read `json.loads(posts.schema.metadata[b"loxodrome"])`
for coverage, rejections and survey findings.
