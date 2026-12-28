Begin at `from_spot`. Take the nearest remaining end, traverse its
line from there and repeat. Break equal distances by longer plan
length first, then by the drawn sequence of bearings clockwise
from north and distances. Coincident points have no bearing and
sort first. Prefer the start when both ends tie on the same line.
Keep duplicate positions. The search compares n(n+1) endpoints
for n lines. It need not find the shortest route.

# Errors
An unavailable direction or a point over 20 km by chord from
`from_spot` prevents construction. See [`AnyLine::through`](../loxodrome_rules/struct.AnyLine.html#method.through).

# Panics
An empty list leaves only the origin. The host requires at least
two positions. Unordered route keys or a native call also panic.
