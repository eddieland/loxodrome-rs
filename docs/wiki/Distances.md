# Distances

The crate `loxodrome-rs/`: distances between points on the Earth, and between sets of points and lines. The package `loxodrome/` has the same for Python, and beside it `loxodrome.rules` for [[Rules]] in Python. The crate uses the root Cargo lockfile and can also be built on its own. The Python package and the examples share the root uv lockfile. The [[Engine]] does not use it to judge. A test of the engine compares its own distances with it.

Points are latitude and longitude in degrees, as `f64`. Distances are meters. A point is checked before anything is measured, so NaN or a latitude of 95 is an error and no number.

## Sphere and ellipsoid

A `GeodesicAlgorithm` says how far two points are apart ([`mod.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/algorithms/mod.rs)). There are two, and you can write your own.

| | How | Use it for |
| --- | --- | --- |
| `Spherical` | The haversine formula on a sphere with the mean radius of WGS84 | The default everywhere |
| `Geographiclib` | The method of Karney on an ellipsoid, from the crate `geographiclib-rs` | When the sphere is not exact enough |

The two do not agree, and should not. One degree along the equator is 111,195 m on the sphere and 111,319 m on the ellipsoid. The tests `computes_equatorial_degree` and `computes_distance_on_ellipsoid` in [`distance.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/distance.rs) have such pairs. So never compare a distance from one with a distance from the other.

For an arc longer than a quarter turn, the sphere also measures how far the second point lies from the antipode of the first. Close to half a turn the haversine alone can round to one and lose that distance.

A bearing counts clockwise from north, from 0 up to 360. Between two equal points both bearings and the distance are 0, also in a batch. All longitudes name the same place at a pole, and 180° east and 180° west name the same meridian. For points on either side of that meridian, the sphere adds their offsets from it to keep even a tiny separation.

**With heights the distance is another thing.** `geodesic_distance_3d` turns both points into space and takes the straight line, also through the ground. For near points with different heights that is what one wants. For far points it is shorter than any way on the surface.

## Hausdorff distance

For each point of one set, take the nearest of the other. The largest of these is the directed distance. The larger one of the two directions is the distance ([`hausdorff.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/hausdorff.rs)). Each answer has a witness: which two points it comes from. If two candidates are equally near, the one that comes first counts, so the witness does not depend on the way it was searched.

There are two ways to search. With fewer than 32 points in one set, or at most 4,000 pairs, all pairs are measured. Above that, the points of the other set go into an R-tree, and the search stops at the first one that is farther than the best.

**In space the tree does its work.** Boxes and distances are both in meters.

**On the surface it does not, and this is an open fault.** The boxes are in degrees and the distances to points are in meters, and the tree compares the two. That has two results:

- Nearly every box looks nearer than any point, so nearly every pair is still measured. The tree saves nothing.
- Across the line where the date changes, a box looks 360 degrees away. If another point is only some hundred meters away, the search can stop before it opens that box, and the distance comes out too large. With all pairs it is right.

A change to the tree layout can change which box is missed. Before updating `rstar`, compare the indexed answer with all pairs, as in `indexed_search_finds_the_nearer_point_across_the_antimeridian`.

To mend it, put the points into the tree by their place in space, as the search with heights does. On a sphere the nearest in space is also the nearest on the surface. On an ellipsoid that is almost so, so it needs a margin. [`chamfer.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/chamfer.rs) has the same tree, and the same fault.

## Lines

A line is turned into points first ([`polyline.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/polyline.rs)). `DensificationOptions` says how close they lie, by meters or by an angle. The Hausdorff distance is then that of the points. So the answer is as fine as the spacing, and no finer.

- The points follow the shorter great-circle arc of the sphere, also if the distances are taken on an ellipsoid. At exact antipodes either way is as short, and the line starts with bearing 0. The samples turn by equal angles from the start in the direction of its bearing.
- Two equal positions after one another count once. The numbers in a witness count the points after that, and not the positions that you gave.
- There is a largest number of points. More is an error, and it is found before any are made. Without it, one wrong unit would fill the memory.

The rings of a polygon are measured in the same way ([`polygon.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/polygon.rs)). What lies inside does not count. An outer ring goes against the clock and a hole with it, and both are closed. That check works in degrees as if they were flat, so a ring across the line where the date changes can be refused.

**Chamfer distance** takes the mean, the sum or the largest of the same nearest distances. The largest is the Hausdorff distance again. With the mean and the sum there is no witness, because no single pair explains the answer.

## If you change it

- `cargo test` in the folder has the values from GeographicLib with which the ellipsoid is compared.
- `cargo bench --features bench` measures distances and the making of points. A change of the search needs it, and a test that compares both ways of searching.
- The feature `python` builds the same functions for Python ([`python.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/python.rs)). It has no logic of its own. The package has one native module, built in [`python/`](https://github.com/eddieland/loxodrome-rs/blob/main/python/src/lib.rs): it takes these functions in (feature `bindings`) and has the engine below them as `rules`. The package in `loxodrome/` puts classes with names and checks of types around them, and `_loxodrome_rs.pyi` there says what the module has.
