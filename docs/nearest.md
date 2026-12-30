# Equal distances

Take the point (5, 5) beside (0, 0), (5, −5), (10, 0) in metres.
Both ends are √50 m away on paper. Here are the projected distances
from the start, with the plane at that start, before making pins.
Run `cargo test -p loxodrome-engine the_strict_nearest_kerb`.

| Turn | First edge, mm | Second edge, mm | Strict end | Display end |
| --- | ---: | ---: | --- | --- |
| 0° | 7071.049 | 7071.049 | first | first |
| 90° | 7071.090 | 7071.009 | last | first |
| 200° | 7071.010 | 7071.103 | first | first |
| 315° | 7071.078 | 7071.024 | last | first |

The pins can be 10 m apart. Even the first pin need not be exactly
(0, 0). The perpendicular can land just inside the first segment.
The park's [post.near](../tests/park/rules/post_near.py) checks this
shape with a post at the start. Its judgement plane starts at the frame.
The example still checks a 7071 mm finding and a pin near (0, 0)
in all four drawings, with the usual 2 mm check on positions.

## What the grid buys

Equality for measurement means equal computed distances on the supplied
map. A nanodegree is at most about 112 µm on either axis. Half a step
on both axes can move a vertex by 56√2 µm. Rounding the projected
coordinates adds up to another √2/2 µm. That suggests 80 µm per
vertex. In a fixed plane, moving both endpoints by at most 80 µm
moves any fixed fraction by at most 80 µm, by linear interpolation.
Moving the query as well changes the distance by at most 160 µm.
Taking a minimum preserves this bound. Two distances can move in
opposite directions, hence **320 µm inclusive for display**.

This is a convention. It can join deliberately distinct clearances.
It does not bound a change of plane, the drawing solver, chord lengths,
chain fractions, survey error or the final pin rounded back onto Earth.
It cannot guarantee that every rotation picks the same place. Even a
tiny displacement across the edge of the band can move a pin a long way.

Find the minimum first. For example, with distances 1321, 1320, 1160,
1000 µm in drawing order, choose 1320 for display and measure 1000.
Comparing neighbours could admit 1321. Keeping only one provisional
winner could lose 1320. The strict search can start anywhere. Revisit
earlier edges in drawing order with the final radius, including boxes
outside the strict search. Both passes are linear in the worst case.

## Which choices can move?

| Choice | Tie and consequence |
| --- | --- |
| `line_nearest` (`.nearest`), `border_nearest` | Strict distance, then first drawn edge. For display use `nearest_pin` on either. The closing edge comes last. |
| `length_before`, `line_direction_deg` | Keep an owned station. Otherwise project strictly. An earlier arm can have an entirely different bearing or distance along the walk. |
| `distance_to_thing`, `thing_distance`, `border_distance` | Only the minimum matters. Keep contact, containment, border, range and ownership tests. `place_distance` measures the two supplied pins. |
| `near`, `near_if_covered` from a place or thing | Strict distance then UTF-8 id, including the first possible missing item. The radius stays inclusive. An earlier id 0.1 mm farther away can hide a missing read or change the first measured value. Never use approximate equality in this sort. |
| `nearest_gap` | The continuous lower envelope determines values, switches, rates, mean and share. Ordinary ties use the incoming target at a switch, earlier oriented feature over a stretch. |
| `paired_gap`, `height_above` | Pair by length fraction. The smaller sum of endpoint chords chooses orientation, then geographic endpoint order. A different orientation can change the whole curve. Keep it strict even on a near tie. |
| Profiles, including `heights` | Ordinary min and max take the first equal unrounded extremum. Signed values and surveys have no horizontal display allowance. Walks return all candidates. |
| `place_along`, `crossings`, `own_crossings` | Station order, exact contacts, shared vertices, repeated occurrences and turn-backs have their own rules. No nearest-distance contest. |
| Rule code | The park's `closest`, `leaning`, `rope`, `pit.sides` and `slide.gap` select, sort or construct geometry in author code. The core cannot reinterpret those comparisons. |

For `nearest_gap` and `paired_gap`, `min_pin` and `max_pin` retain the
strict value. Choose the first candidate in walking order within the
band of that value. Visit each clipped piece's start, interior minimum
if any, and end. The returned `after` locates the displayed station.
`pin_at` fixes the station. For a nearest gap prefer the first right
edge by input list and drawn order within the band of the station's
nearest distance, still at most 320 µm above the strict reading.
An edge can qualify even if another is closer everywhere. This costs
a scan of the right edges in addition to the walk for extrema.
See [the profile contract](../contract.md#profiles-along-lines).
