# loxodrome

Distances on the Earth, and rules on a map of your own, computed in Rust, for Python.

```bash
pip install loxodrome
```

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

## Many at once

```bash
pip install loxodrome[vectorized]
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
pip install loxodrome[shapely]
```

```python
from loxodrome import Point
from loxodrome.ext.shapely import from_shapely, to_shapely

there = to_shapely(Point(12.5, -45.0))
back = from_shapely(there)
```

It knows `Point`, `Point3D`, `LineString` and `BoundingBox`. Another kind of geometry raises `TypeError`. A line with heights and a polygon that is no rectangle raise `InvalidGeometryError`.

For a map of things to judge, use [`loxodrome.ext.tables`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/tables.md). It takes Shapely points, ordered lines with or without heights and single-ring polygons. Install `loxodrome[arrow]` for Arrow tables and for findings and gaps with optional GeoParquet points.

## Rules on a map of your own

`loxodrome.rules` checks a map. You say in a TOML file what there is on it, a rule measures something, and the answer is a finding, nothing, or "no verdict" with the reason.

```python
from loxodrome.rules import AtLeast, Length, Measured, rule
from playground.kinds import Swing


@rule("swing.room", version=1, limit=AtLeast("min_room_mm", Length))
def swing_room(swing: Swing) -> Measured:
    """Seats of a swing hang far enough apart."""
    return Measured(swing.length() / swing.seats)
```

`Swing` is printed from your TOML file, so an editor knows what a swing has, and a type checker finds a wrong unit. `lox check FOLDER` prints it, and tries each rule on the examples below it. How to begin, and rules in Rust and TypeScript: [the repository](https://github.com/eddieland/loxodrome-rs#readme).

For two banks of a stream, `nearest_gap(left, right).min()` from `loxodrome.rules` gives the least distance between them, with both places. Use `paired_gap` to compare places the same fraction of the way along each bank. See [a walk along a stream](https://github.com/eddieland/loxodrome-rs#a-value-all-along-a-line).

## State

The names here can change until version 1.0. The command `loxodrome` is for trying an installation, and needs the packages for development.
