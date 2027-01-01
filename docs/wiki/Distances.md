# Distances

Need the distance between two points on Earth? Use `loxodrome-rs/` in Rust or `loxodrome/` in Python. Give latitude and longitude in **degrees** (`f64`). Get metres back. NaN or a latitude of 95° is an error. A map rule uses the [[Engine]] and its own geometry instead. See [[Exact positions]] for the different rules at a pole.

The crate shares the root Cargo lockfile and can also be built on its own. The Python package and examples share the root uv lockfile. The package also contains `loxodrome.rules` for [[Rules]] in Python.

## Sphere and ellipsoid

A `GeodesicAlgorithm` says how far two points are apart ([`mod.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/algorithms/mod.rs)). There are two, and you can write your own.

| | How | Use it for |
| --- | --- | --- |
| `Spherical` | The haversine formula on a sphere with the mean radius of WGS84 | The distance library's default |
| `Geographiclib` | The method of Karney on an ellipsoid, from the crate `geographiclib-rs` | When the sphere is not exact enough |

The choice of surface matters. One degree along the equator is 111,195 m on the sphere and 111,319 m on the ellipsoid. The tests `computes_equatorial_degree` and `computes_distance_on_ellipsoid` in [`distance.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/distance.rs) have such pairs. Choose the same surface for both sides of a test.

For an arc longer than a quarter turn, the sphere also measures how far the second point lies from the antipode of the first. Close to half a turn the haversine alone can round to one and lose that distance.

Bearings count clockwise from north in degrees. On the surface, all longitudes at the same pole identify one point. On the sphere and Earth-like ellipsoids such as WGS84, coincident surface points give zero distance and zero bearings, including in a batch. See `different_coordinates_of_one_point_are_zero` in `distance.rs`.

180° east and 180° west name the same meridian. For points on either side, the sphere adds their offsets from it to keep even a tiny separation.

**With heights**, `geodesic_distance_3d` takes the straight line in space. For distant points that line can pass through the ground. At either pole, converting equal heights and different longitudes to Cartesian coordinates can leave a tiny chord through rounding. On WGS84 at height zero, longitudes 0° and 180° gave about 7.84 × 10⁻¹⁰ m.

## Projected maps

A `ProjectedCrs` goes between degrees and the metres of a map ([`crs.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/crs.rs)). Each formula has a file in [`projection/`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/projection/mod.rs). No measurement uses these metres, because a map stretches the ground. The [plan for projections](https://github.com/eddieland/loxodrome-rs/blob/main/docs/projections.md) says how the parts fit and what comes next.

Web Mercator puts the geodetic latitude of WGS84 on a sphere with the equatorial radius, 6,378,137 m. That is not the mean radius of `Spherical`. The northward formula is asinh(tan(latitude)), which keeps its digits next to the equator. A latitude beyond atan(sinh(π)), about 85.05°, is an error, because the poles lie at infinity and a point moved to the edge would be a guess.

## Hausdorff distance

For each point of one set, take the nearest of the other. The largest of these is the directed distance. The larger one of the two directions is the distance ([`hausdorff.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/hausdorff.rs)). The two points that give the answer are called its **witness**. If two candidates are equally near, the one that comes first counts, so the witness does not depend on the way it was searched.

There are two ways to search. With fewer than 32 points in one set, or at most 4,000 pairs, all pairs are measured. Above that, the points of the other set go into an R-tree. With heights the tree uses straight distances in space, in meters.

On the surface, Hausdorff and Chamfer put each latitude and longitude on a unit sphere. This keeps neighbors together across the 180th meridian. The tree gives points in order of straight distance through the sphere. For each one the chosen algorithm measures the actual surface distance.

The straight distance times the smallest radius of curvature is a lower bound on the surface distance. On an ellipsoid with axes a and b, this radius is b²/a. The search stops only when that bound, with room for rounding, exceeds the best distance so far. This leaves room for ties and for the ellipsoid to give a different order from the sphere. A custom `GeodesicAlgorithm` can supply this bound through `minimum_radius_m`. The default is zero and skips no candidate.

See `first_candidate_wins_even_across_the_date_line` and `chord_order_can_differ_from_ellipsoid_order` in [surface.rs](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/surface.rs).

## Lines

A line is turned into points first ([`polyline.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/polyline.rs)). `DensificationOptions` says how close they lie, by meters or by an angle. The Hausdorff distance is then that of the points. So the answer is as fine as the spacing, and no finer.

- The points follow the shorter great-circle arc of the sphere, also if the distances are taken on an ellipsoid. At exact antipodes either way is as short, and the line starts with bearing 0. The samples turn by equal angles from the start in the direction of its bearing.
- Consecutive equal positions count once. A witness gives indices in the resulting sample, which can differ from the original indices.
- There is a largest number of points. More is an error, and it is found before any are made. Without it, one wrong unit would fill the memory.

The rings of a polygon are measured in the same way ([`polygon.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/polygon.rs)). What lies inside does not count. Close both rings. Draw the outer ring counterclockwise and a hole clockwise. That check works in degrees as if they were flat, so a ring across the line where the date changes can be refused.

**Chamfer distance** takes the mean, the sum or the largest of the same nearest distances. For the maximum, Chamfer compares each candidate with the current winner. Within 10⁻¹² m of that winner it keeps the earlier pair. Its result can therefore differ slightly from Hausdorff. With the mean and the sum there is no witness, because no single pair explains the answer.

## If you change it

- In `loxodrome-rs/`, `cargo test` compares ellipsoid distances with values from GeographicLib.
- `cargo bench --features bench` measures distances and the making of points. A change of the search needs it, and a test that compares both ways of searching.
- The feature `python` builds the same functions for Python ([`python.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/python.rs)). The distance algorithms stay in Rust. The package has one native module, built in [`python/`](https://github.com/eddieland/loxodrome-rs/blob/main/python/src/lib.rs). It includes the distance functions (feature `bindings`) and the engine as `rules`. The package in `loxodrome/` adds typed classes. See `_loxodrome_rs.pyi` for the interface.
