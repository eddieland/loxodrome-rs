# Along a line

Where do two slides come closest? In [post_passage](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_passage.py) one runs from (0, 0) to (4, 0). The other runs from (4, 1) to (0, −1). Check only the ends and you miss the crossing at (2, 0). Both places in the finding are there. The gap is zero.

A **profile** gives a value all along the first side. Ask for its minimum and both places, the mean or the share of the walk below a limit. Use the reading's value to judge the gap. Measuring again between the pins can give another answer.

## Which points belong together?

**Paired gap** takes the same fraction *s/L* along the second bank at distance *s* out of *L* on the first. Merge the two sets of fractions in order. This takes linear time and space. A detour on the right changes the length used to pair interior places, even on parts of the bank outside the detour.

**Nearest gap** takes the least distance to the entire second bank, even when the walk is shortened. Its value is continuous. The place that gives it can jump from one arm to another. Exchanging banks preserves the minimum over the whole walk in the same plane, but can change the maximum, mean and share.

A shorter first side changes which places you visit. It leaves the second side available in full for a nearest search. For an example where the choice changes a verdict, see `test_walk_a_bend_and_a_stream_opening_from_a_point` in [test_along.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_along.py).

**Change over a distance** (`change_over` in Python and Rust, `changeOver` in TypeScript) takes the height at the end of a window less the height at its start. For example, `heights(chute)?.change_over(meters(5.))?.min()?` finds the greatest fall on a descending chute. Consider both the bends and the starts one window before them. Between these starts the change is affine. Merging the two ordered lists takes linear time. Both pins follow the first side, even for a change of height above another line.

## In which direction?

[`along.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along.rs) measures along a chain of lines. A chain is in the given order. Adjacent ends must have the same map position. Try the first line as drawn and then reversed, turning each later line to meet it. A single first bank starts as drawn.

Turn the whole second chain if that lowers the sum of the two end chords. At a tie with distinct ends on both sides, pair the smaller ends in latitude then longitude order. Compute these four chords from the two latitudes and the absolute longitude difference. This preserves a reflection tie about a meridian even after moving both walks east or west. The order of the longitudes themselves can still change at the date line.

A closed side starts at its first drawn position. When both sides are closed, keep their directions. If only the first side is closed, start the second at its greater end. If only the second side is closed, reverse it when the first starts at its smaller end.

Add the chord lengths of each bank separately. The first sets the distances along the walk. Use one plane at the start of the first bank, with all positions within 20 km of it. Each projected coordinate rounds to a micrometer. Between positions interpolate in this plane. The measured gap uses these coordinates directly.

A displayed place is at the same fraction on its Earth chord, moved onto the ellipsoid and rounded to the map grid. Moving back onto the ellipsoid can shift it in the measuring plane. A remeasurement can also use a different plane. Use the profile's value for the comparison.

### Two answers for the same pair of pins

Try a 19 km bank and a very short edge near the 17.1 km mark. Use the park's slides at the equator. The coordinates below are in nanodegrees. Run from the repository root after `make measures` with uv installed. This uses the same test interface as [test_along.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_along.py).

```bash
uv run python - <<'PY'
from pathlib import Path
from loxodrome.rules import core, m, nearest_gap
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map

schema = Use(Path("tests/park")).schema
from tests.park.kinds import Slide

rows = {"crs": "OGC:CRS84", "slide": [
    {"id": "S", "geometry": [[0, 0], [170680156, 0]]},
    {"id": "T", "geometry": [[153612098, 0], [153612100, 0]]},
]}
on = Map.of_rows(schema, rows)
first, second = core.things(schema.kinds.index(Slide))
core.begin(first, -1)
reading = nearest_gap(Slide(first), Slide(second)).at(m(17100))
print("Profile", round(reading.value.count("mm"), 3), "mm")
print("Between pins", round(reading.at.distance_to(reading.beside).count("mm"), 3), "mm")
on.close()
PY
```

```text
Profile 19.012 mm
Between pins 12.133 mm
```

The second calculation answers a different question. It measures the places after the first one has been moved from its chord back onto the ellipsoid. Rounding to whole millimetres still leaves a difference.

## Where a piece ends

On each edge of the walk, [`nearest.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along/nearest.rs) projects the moving place onto each candidate segment. Split where the projection reaches either end. Outside, use the displacement to the fixed tip. Inside, use the signed perpendicular distance. Each squared distance is quadratic in the fraction along the walk edge.

Merge two such lists by keeping the lower curve on each overlap. Solve the difference of the quadratics for **both** roots inside. The lesser distance can switch twice. A switch can be a maximum, even halfway between drawn positions. Give a shared tip one identity and prefer its own segment's perpendicular wherever that foot is inside. At a switch show the incoming match. For equal curves over a stretch prefer the earlier feature of the oriented second chain.

See `a_foot_and_an_endpoint_can_exchange_twice` and `widest_at_a_switch_between_two_ends` in [nearest.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along/nearest.rs).

A balanced tree of boxes around consecutive runs of the second bank saves most comparisons on an ordinary stream. Visit the nearer box first. Distance to a single segment is convex along the walk edge. The larger of its two end distances therefore bounds the nearest distance everywhere on that edge. Round this bound outwards and skip a box only when its distance from the walk edge's box exceeds it. Deep folds and overlapping boxes can still require every pair of edges. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#profiles-along-lines) counts the search and limits the pieces.

## What a piece gives

Between consecutive breaks the displacement is **a + t d** for *t* from 0 to 1. This gives the entire curve, including when the banks cross.

* Its length is convex. The maximum is at an end. Also test the minimum at **−(a · d)/(d · d)** if inside. Compare the unrounded values in order, keeping the first at equality. There is no sampling step.
* Rounding projected vertices contributes at most √2 µm to a distance at fixed fractions, hence also to the minimum over the second bank. This bounds coordinate rounding in this plane alone, including the length-weighted mean with those same fractions and weights. The calculations use binary64. The profile has no stated geodesic error bound. Nearly tied places can change order. Even a small error near the threshold can change the full share if a long part lies at the limit.
* To find how much is below a limit, intersect the displacement segment with the open disk of that radius. A constant part at the limit counts for nothing. Weight each fraction by its length on the first bank.
* In axes along and across **d**, integrate **√(x² + h²)** at constant offset *h*. [`curve.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along/curve.rs) uses the sum of the two radii to avoid subtracting near-equal primitives. The inverse hyperbolic tangent comes from pinned `libm`. The derivative increases on each piece, so both end slopes suffice for its greatest magnitude.
* Heights and signed height differences are affine. The mean on a piece is the average of its ends. A vertical jump gives no single height. A missing height matters only on a piece the question needs. A rate looks ahead at a bend or switch and back at the end of a stretch.

The rule libraries find swings in one pass over the walk. Each clipped
piece has affine height or a gap equal to the norm of an affine vector.
The norm is convex, so its only possible interior turn is a minimum,
including a crossing at zero. The walk includes that foot and both ends
of each piece. This includes the ends of a section and every switch of
nearest target, where the lower envelope can have a peak. At a switch
the two pieces round their shared end separately, so `readings()` and
`max()` can differ in the last digit.
The readings include every turning point, but a change that matches
the limit to the last digit can fall on either side because of
ordinary floating-point rounding far below a micrometer. Even a tiny difference can break a tie.
Keep the first and last visit to each extreme
to end one swing early and start the next late.

## What gets reused

A profile belongs to one judgement. All input lines count as reads for edits. Sections share the same edges, retaining the line, index and direction for each witness. A spot uses binary search. One walk gives the extremes, mean and largest absolute rate. Later questions use that summary. A new threshold or a request for all readings walks the selected pieces again.

A repeat of the last whole profile on unchanged map lines reuses it when the field and both lists match. Keep the profile to reuse it across other calls. A line made by a measurement can grow, so asking anew always rebuilds it.

Run `make bench-along` for [the comparison with the vertex loop](https://github.com/eddieland/loxodrome-rs/tree/main/bench/along).
