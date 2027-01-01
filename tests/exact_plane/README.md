# A second plane

Run `python3 -m unittest discover -s tests/exact_plane` from the root.
Python standard library only. Give plane.py lines of at least two distinct
positions in whole µm. Use tuples. For example, the mower's
`nearest([(0,0),(2,1)], (0,1))` gives squared distance 4/5 µm² and
foot (2/5, 1/5). Compare squared distances with squared nonnegative limits.
Length bounds have width at most one unit of 2⁻⁸⁰ µm per edge by default.
Read turns as atan2(clockwise component, dot product), with reversal +180°.

## Choices before reading Rust

Sources were flat-maps, geometry and the Engine, Exact positions, Distances
and Along a line wiki pages (the latter is under docs/wiki). These points
needed a choice or a parameter.

* The plan gives no factors or rounding for retrace and pin ties. Default
  to exact geometry. Supply a nonnegative allowance separately. For a
  retrace use strict projected run and inclusive perpendicular offset as
  suggested by the wiki. Exact reversals always count.
* Keep rational places until display. Half-µm rounding direction is open.
  For overlaps return both ends **per edge pair**, once per first-line
  station, ordered along that line. Count adjacent reversals at the turn,
  including across a closed seam. Own contacts here deduplicate exact places
  before display. No heights or collapsed whole drawings.
* For side use the first nearest directed edge, including at bends and
  beyond tips. Positive means left. A repeated visit needs a station to
  disambiguate it. Between places project each independently, first tie
  wins, then keep intermediate vertices and follow request order even
  backwards. Equal stations yield a zero walk. No endpoint snapping here.
* The wiki gives even-odd membership including borders. Apply it across
  all rings together, closing each implicitly, even on the shed hole.
  The plan gives no general error budget for full readings or flat angles.

Run `python3 tests/exact_plane/drawings.py > /tmp/mower.jsonl`.
Each id gives the family, µm per count and translation sign. The two far
copies approach opposite corners of the square. A false counted flag
means an E4-style example on the µm plane, unsuitable as a counted row.
The 20 km ±1 probes put the query on a separate feature. Limits and
distances along the walk (at) are in µm. Factors 1 through 4 probe the
unspecified allowances without assuming which one applies.
