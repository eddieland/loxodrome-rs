# Equal distances

From (5, 5) both ends of (0, 0), (5, −5), (10, 0) are √50 m away.
Turn the [example](../tests/park/rules/post_near.py) by 90° and the
grid can make the last end about 0.08 mm nearer. The pin jumps 10 m.

Measure with `place.distance_to(line)` or `border_distance(area, place)`.
For the pin, use `nearest_pin(drawing, place)` from the generated kinds
(`nearestPin` in TypeScript). Project onto the first edge within **about a
third of a millimetre** of the unrounded minimum. Count repeated edges and
close an area last. The example points near (0, 0) at all four turns.

An edge within the 0.32 mm cutoff always counts. Floating-point rounding
can admit one beyond it by less than 0.0001 µm. For the same drawing and query, Python, Rust and TypeScript agree
on the native host and the page.

## Why about a third of a millimetre?

In a fixed plane, rounding a vertex to the map grid and then projecting
it can move it by about 80 µm. The same estimate applies at a fixed
fraction along an edge. With the query point moving too, a distance can
change by about 160 µm, and two distances can change in opposite directions.
At the antimeridian, both `.nearest` and `nearest_pin` can miss by one
nanodegree of longitude (about 111 µm at the equator).

This display convention can group distinct distances. It cannot guarantee
the same pin across changes of plane or all rotations.

Find the minimum first. For edges 1321, 1319, 1160 and 1000 µm away,
measure 1000 and pin 1319. Comparing neighbours could admit 1321.
Revisit earlier edges against the final limit, even outside the boxes
visited by the strict search.

## What stays strict?

- `.nearest`, `border_nearest`, `length_before` and `line_direction_deg`
  keep the closest projection when one is needed. A different arm can
  change the height, station or bearing.
- `near` and `near_if_covered` keep distance then id order, the inclusive
  radius and the cutoff for possibly missing neighbours.
- `nearest_gap`, `paired_gap`, `height_above` and `heights` keep their
  profiles and extrema. Crossings and `place_along` follow the walk.

[0.1.0 rules](rule-stability.md) opt in only by changing source.
In the [comparison](../bench/nearest.mjs) old modules agreed on the
park, frozen rules and 256 generated maps. Measuring again to the new
pin changed 52 distances by at least 0.1 mm and nine rounded values.
On map 5, 918.498 mm becomes 918.688 mm, enough to fail a 918 mm limit.
