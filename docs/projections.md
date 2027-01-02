# Projections

**Web Mercator is built. The rest of this page is a plan.**

[Distances](distances.md) need only degrees. Surveys and web maps often come
in metres of a projected map, and [tables](tables.md) ask you to turn those
into WGS84 first. The distance library should do that without another
package. It can grow like a small [PROJ](https://proj.org), one map at a
time, without a change to the calls that are there.

## How the parts fit

| Part | What it is | State |
| --- | --- | --- |
| `Point` | Latitude, longitude in degrees on some datum | built |
| `ProjectedPoint` | `x_m` east, `y_m` north and the CRS they belong to. Has `unproject`. | built |
| `ProjectedCrs` | A formula, its numbers and the datum of its degrees. Has `project`. | built, with EPSG:3857 |
| `Datum` | The ellipsoid and the frame that degrees refer to | with the second datum |
| `DatumShift` | Degrees on one datum to degrees on another | with the second datum |
| `Transform` | From one CRS to another: unproject, shift if needed, project | with the second CRS |

Every path between two maps goes through degrees. So a new map needs its own
two formulas and none for each pair.

## What is settled by this shape

1. **One type for every map.** UTM and a national grid are values of
   `ProjectedCrs`, and not classes or functions of their own.
2. **Always metres, always east then north.** EPSG gives some maps in feet or
   with north first. A loader turns those around, and `x_m` keeps its meaning.
3. **Degrees and metres have different types.** Nobody has to ask which axis
   comes first in a pair of numbers.
4. **Off the map is an error.** It names the CRS. Nothing is moved to the edge.
5. **An unknown step is refused.** Two datums without a known shift have no
   `Transform`. British National Grid is refused until its shift is there,
   because its formula alone puts a WGS84 position about 100 m away.
6. **The formulas know no codes.** A CRS with your own central meridian uses
   the same file as one from the registry. Its `epsg` is `None`.
7. **A projected point knows its CRS.** The way back cannot take the wrong map.
   Metres from a file have no CRS until the caller names one. That is the one
   place where a wrong name goes unnoticed.
8. **The rule engine transforms nothing**, as in [flat maps](flat-maps.md).

## Order of work

Each row is one pull request, with positions from PROJ or GeographicLib as
its test, and the accuracy and the area where it holds on this page.

| | What | Why then |
| --- | --- | --- |
| 1 | One web map tile: the tile at a point, its bounds, parent and children, and metres for each pixel | Uses only what is built |
| 2 | [The tiles that a shape touches](#tiles-that-a-shape-touches) at one zoom | Needs the tile of row 1 |
| 3 | Many points at once for NumPy, with one CRS for the batch | One loop serves every later map |
| 4 | Transverse Mercator, UTM zones and `Transform` | Most surveys in metres |
| 5 | Scale and the angle to true north at a point | Needs a second map to get the shape right |
| 6 | Azimuthal equidistant around a point, and equal-area | Local plans and areas |
| 7 | Lambert conformal conic and Albers | State and national grids |
| 8 | `Datum` and `DatumShift` with seven numbers | The first grid that is not on WGS84 |

## Tiles that a shape touches

The path of a side is settled. The other rows are proposed, and open until
row 2 starts. A call takes a `Point`, `LineString`,
`Polygon` or `BoundingBox` and a zoom, and gives each `Tile` once, in order.
Tiles count x from the west and y from the north, as most web maps do.

| Question | Proposal |
| --- | --- |
| Which way does a side run between two corners? | **Settled:** straight on the map, because the shapes are drawn on one. The distance functions follow the great circle instead. At 45° N the two are about 2 cm apart on a side of 1 km and 200 m on one of 100 km. For a line, `LineString.densify()` first follows the great circle. A polygon in Python has no such call, so an option for it can come later. |
| Does a height matter? | No. A tile reaches from the ground up without end, so a place above another has the same tile. |
| Is it exact? | Walk each side from tile to tile. Samples along a side can miss a tile that it cuts at a corner. |
| What about the inside? | A polygon and a box take the tiles inside them too. A tile wholly inside a hole is left out. |
| And a place on the border of two tiles? | A point has one tile, the one to the east and south. A polygon or a box needs some area in common with a tile, so the bounds of a tile give that one tile back. |
| And the 180th meridian? | A box may cross it, as `BoundingBox` does now. A side of a line that spans more than 180° goes the shorter way. |
| And past 85.05°? | An error, as for a point. The caller clips first, so that nobody takes the answer for the whole shape. |
| How many can there be? | Four times as many with each zoom. A cap refuses too many before any are made, like `sample_cap`. |

## Not planned

- The whole EPSG registry, WKT and PROJ strings. Codes are added with the maps
  they name.
- Grids of corrections inside the package. They are large files. A caller
  could supply one later as another kind of `DatumShift`.
- Heights. A projection is flat, and a change of vertical datum is its own work.
