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
| 1 | Many points at once for NumPy, with one CRS for the batch | One loop serves every later map |
| 2 | Transverse Mercator, UTM zones and `Transform` | Most surveys in metres |
| 3 | Helpers for web maps: tiles, their bounds and metres for each pixel | Uses only what is built |
| 4 | Scale and the angle to true north at a point | Needs a second map to get the shape right |
| 5 | Azimuthal equidistant around a point, and equal-area | Local plans and areas |
| 6 | Lambert conformal conic and Albers | State and national grids |
| 7 | `Datum` and `DatumShift` with seven numbers | The first grid that is not on WGS84 |

## Not planned

- The whole EPSG registry, WKT and PROJ strings. Codes are added with the maps
  they name.
- Grids of corrections inside the package. They are large files. A caller
  could supply one later as another kind of `DatumShift`.
- Heights. A projection is flat, and a change of vertical datum is its own work.
