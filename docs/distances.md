# Distances, bearings, areas and Hausdorff distance

Use these functions directly, without a schema or rules. The Python package
and the [Rust library](../loxodrome-rs/README.md) measure on Earth. The rule
engine uses [its own geometry](geometry.md#what-the-engine-measures).

For Python, start in an empty folder with [uv](https://docs.astral.sh/uv/)
on a [supported system](packages.md#wheels).

```bash
uv init --bare --name survey --python 3.12
uv add loxodrome
```

Save each Python block as `measure.py` and run `uv run python measure.py`
after installing any extra shown above it.

## Measure a distance

```python
from loxodrome import Point, geodesic_with_bearings, hausdorff

origin = Point(lat=0, lon=0)
east = Point(lat=0, lon=1)

result = geodesic_with_bearings(origin, east)
print(result.distance_m, result.initial_bearing_deg, result.final_bearing_deg)

witness = hausdorff([origin], [east])
print(witness.distance_m, witness.a_to_b.origin_index, witness.a_to_b.candidate_index)
```

The two points are one degree apart along the equator. Expect about
111,195 metres on the sphere, both bearings 90° clockwise from north,
and the same distance with witness indices 0 and 0. On WGS84 the arc
is about 111,319 metres.

```python
from loxodrome import Point, geodesic_distance_on_ellipsoid

a = Point(lat=0, lon=0)
b = Point(lat=0, lon=1)
assert round(geodesic_distance_on_ellipsoid(a, b)) == 111319
```

## What it measures

- **On a sphere**, `geodesic_distance`: uses a mean radius of 6,371,008.8 m. It can differ from WGS84 by about half a percent.
- **On an ellipsoid**, `geodesic_distance_on_ellipsoid`: WGS84, or one of your own. Use it when that half percent matters.
- **Straight through space**, `geodesic_distance_3d`: between points with a height, `Point3D`.
- **Bearings**: the direction in which the shortest way starts and ends.
- **Hausdorff distance**: how far two sets of points are apart at most, and which two points decide it. For each point in A, find the nearest point in B. The largest such distance is the directed distance from A to B. The symmetric distance takes the larger of both directions. The clipped ones look only at a part of the map. Only the points count that you hand over: give a line as `line.densify()`, or the way between its points is missing. `hausdorff_polygon_boundary` does that by itself for two polygons, and gives the distance alone.
- **Areas** of polygons, on the ellipsoid.

**Latitude comes first, in degrees.** Map rows for rules use longitude first in integer nanodegrees. A value out of range raises an error that says which one. Two numbers in the wrong order go unnoticed where both are in range. No measurement projects its points. [Projected maps](#projected-maps) are a separate step.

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

## Polygon areas

With the vectorized extra above, measure a one-degree square on WGS84.
Close the exterior counterclockwise. The offsets count coordinate rows
up to each ring boundary, then rings up to each polygon boundary. Holes run clockwise and subtract area.

```python
from loxodrome import vectorized as vz

ring = [(0, 0), (0, 1), (1, 1), (1, 0), (0, 0)]
plots = vz.polygons_from_coords(ring, [0, 5], [0, 1])
print(vz.area_batch(plots).to_python())  # square metres
```

## Projected maps

Web maps draw in Web Mercator, EPSG:3857. Project a point to its metres and back:

```python
from loxodrome import Point, ProjectedCrs

web = ProjectedCrs.from_epsg(3857)
there = web.project(Point(lat=45, lon=90))
print(there.x_m, there.y_m)  # about 10018754.17 east and 5621521.49 north
print(there.unproject())
```

The projected point keeps its map in `there.crs`. For metres from a file, name
the map yourself: `ProjectedPoint(x_m, y_m, web).unproject()`.

These metres are stretched by about 1 / cos(latitude), twice as long at 60°.
Use them to place things on such a map. For a distance on the ground, give
the degrees to `geodesic_distance_on_ellipsoid`.

The map ends about 85.05° north and south. A place off it raises
`OutsideCrsError`. Nothing is moved to the edge. Any other EPSG code raises
`UnsupportedCrsError` for now. See [what comes next](projections.md).

## With Shapely

```bash
uv add 'loxodrome[shapely]'
```

```python
from loxodrome import Point
from loxodrome.ext.shapely import from_shapely, to_shapely

there = to_shapely(Point(12.5, -45.0))
back = from_shapely(there)
print(back)
```

It knows `Point`, `Point3D`, `LineString` and `BoundingBox`. Another kind of geometry raises `TypeError`. A line with heights and a polygon that is no rectangle raise `InvalidGeometryError`.

For tables of map features see [table input](tables.md). For the models, search and sampling algorithms see [Distances](wiki/Distances.md).
