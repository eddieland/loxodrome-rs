# Exact positions

Would moving from Python to a browser change whether two lines touch? The input and the test for contact have to agree. Neither can tell us what happened between two marks on the original map.

Looking for the pin on a finding? [[Rules]] explains how a rule can select a place and what the engine uses by default.

## A gap a screen cannot show

Take the end of a line that should meet another line. A tempting test is “close enough”. At one zoom level both drawings below look the same. At the next, a tolerance might join two ends that were deliberately kept apart.

![An endpoint on a line gives a contact. Moving it one latitude step away leaves about 0.1 mm of daylight.](https://raw.githubusercontent.com/eddieland/loxodrome-rs/main/docs/wiki-images/miss.svg)

Try the two slides in the picture at the equator. One goes from `[0, -3]` to `[0, 3]`. The other starts at `[3, 0]`. End it at `[0, 0]` and `crossings` returns one place. End it at `[1, 0]` and it returns none. The nearest point on the first slide is now 111 µm away in the local plane.

The engine answers the question about the positions it has. Use `crossings` for contact. If the rule means clearance, ask for a distance and give a limit with a unit. A zero-radius search cannot recover the mapper's intent.

## Two grids and a limit

1. **Read the row.** Longitude then latitude, in nanodegrees stored as 64-bit integers. A step north is roughly 0.11 mm. A step east shrinks towards a pole. A surveyed vertex adds a third ordinate in the declared unit. Valid counts fit exactly in a JavaScript number.
2. **Lay down a plane.** [frame.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/frame.rs) converts both points to space on WGS84. Project onto east and north at A and round each coordinate to a whole micrometre. Products of coordinate differences use wider integers. The sign that decides which side of an edge a point lies on is exact on this grid.
3. **Compare in the rule's unit.** Lengths can have fractions. By default the engine rounds to that unit. An exact limit compares the full reading with the setting in base units. It gives no extra room for either grid. A move or turn can put an intended equality on either side of the limit. A one-bit change near a half step can change that count. The engine pins [libm](https://github.com/eddieland/loxodrome-rs/blob/main/engine/Cargo.toml) so the projection uses the same trigonometry in each build.

![Side view of a tangent plane touching the ellipsoid at A. B projects to B prime. The chord from A to B lies below the plane.](https://raw.githubusercontent.com/eddieland/loxodrome-rs/main/docs/wiki-images/plane.svg)

The plan distance here runs from A to B′. Line length adds chords like AB. The plane shortens lengths as you move away from its origin. A row must stay within 20 km of its first position. A row outside that bound gives a `schema.geometry` finding. Only a refused map lists a fatal error in `problems`. [[Engine]] describes which plane each operation uses.

Try [`lox explain`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/explain.md) on a post at `[0, 14592]` beside a frame from `[0, 0]` to `[10000, 4000]`. The distance to the frame is about 1499.478 mm. Measuring to the closest point after it lands on the map grid at `[4974, 1989]` gives about 1499.540 mm. The plan labels the segment with the first distance and mentions the second because they round to different millimetres.

## At a pole

| Input | What happens |
| --- | --- |
| A map row | At latitude ±90° use longitude **0**. Another longitude leaves the row out with a `schema.geometry` finding. Elsewhere longitude runs from −180° inclusive to +180° exclusive. [space.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/space.rs) holds this rule, and the map asks it before the geometry runs. |
| A plan in metres | [drawn_at](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/measure.rs) accepts an origin up to 89° north or south, and offsets up to 20 km. The Python `position` helper raises `SchemaError` outside the limits. |
| Two points in [[Distances]] | Different longitudes at the same pole name one point. Distance and both bearings for coincident points are zero. |

Once points are in space, nearby points stay nearby even across the date line. Averaging +179.99° and −179.99° as numbers would put their midpoint at Greenwich.

## What precision buys

Coordinates on a grid do not make every calculation exact. For a row quantity, `500.5 um` rounds to 501 µm while `0.5005 mm` scales to just below the tie and rounds to 500 µm. If a decimal tie matters, supply the whole count in the smallest unit. [[Along a line]] explains why remeasuring two displayed places can also give another distance. A general bound on geodesic error for those profiles remains open.

Check `who_shares_an_end_touches_there` in [geometry_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/geometry_tests.rs), `places_near_a_pole_are_right_or_refused` and `rows_round_the_binary_product_at_a_half_step` in [tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/tests.rs), and `different_coordinates_of_one_point_are_zero` in [distance.rs](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/distance.rs).
