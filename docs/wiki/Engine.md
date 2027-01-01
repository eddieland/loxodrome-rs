# Engine

Find the nearest part of a net, follow a link, ask whether two lines meet. These are questions for `engine/`. The engine holds the rows and does the geometry. It learns what a net is from the [[Schema]]. The [[Rules]] page explains what it does once a measurement comes back.

The same Rust source builds into the native host, the Python library and the WebAssembly engine for a page. See [[Three hosts]].

## Positions are whole numbers

Read [[Exact positions]] for the two grids, the 0.1 mm miss and the rules at a pole. [grid.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/grid.rs) defines the input units. [space.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/space.rs) checks positions and holds the limits and tolerances. [frame.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/frame.rs) has the arithmetic that converts positions to Earth-centred points in space.

## Space first, then a plane

A judgement normally uses the plane at the first position of the thing being judged. With no position it can start at the first place requested. [measure.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/measure.rs) chooses a new local plane for a reference place more than 20 km away. Other operations have their own origins.

| Question | Where the engine measures |
| --- | --- |
| Distance between two places | In a local plane, or the straight chord through the Earth when the chord exceeds 20 km |
| Distance to a drawing or border | The search plane at the place or first drawing, with the same local origin as `near` |
| Length of a line | Sum of the straight chords in space |
| Direction | A plane of its own |
| Does the area hold the point? How large is it? | Both use the plane at the area's first position |
| Does the survey cover a search? | Test one point in a central projection, then check clearance from nearby border arcs in the search plane |

- **Heights do not count** in a distance, a length or an area. All of these are as seen from above. A line drawn straight up can touch another line or a border at its one position. The contact on the upright line has its first height.
- **A place between two positions** is worked out on the straight line in space, and then put on the ellipsoid. To take the middle of two latitudes and longitudes instead would be off by meters on a long line, and by more near a pole.

`place_along` adds the lengths from the start in the same order as `line_length` and `length_before`. Feeding the length back finds the end even after many trips over the same ground. An exact accumulated length takes precedence over the one-micrometer tolerance, even when two drawn positions are closer than that.

The test `agrees_with_the_geodesic_kernel_at_every_latitude` compares short distances with [[Distances]]. `stays_on_the_chord_everywhere` looks at the places between.

Whether a place lies in an area, and whether two lines cross, is worked out with whole numbers of 128 bits. That is exact, so there is no small number to choose for "almost". The border belongs to the area. For membership and size, the engine uses the **even-odd rule**. Crossing an edge changes inside to outside or outside to inside. Two loops drawn in opposite directions can both add to the size. Drawing the same loop twice leaves only the border.

Two different crossings on one edge can share a rounded map position.
`crossings` keeps both stations so each height can be checked. A rule
can emit both as separate occurrences of the same public key. Repeating
the very same station stops the rule. `own_crossings` counts each map
position once.

For adjacent edges, [`own_crossings`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/chute_turns.py) marks the turn on an exact reversal of any length or when the shorter edge runs back more than 0.1 mm along the longer one and stays within 0.1 mm of it.

## Turns

The [generated helpers](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/angles.rs)
use `turn_deg` for two bearings and one `vertex_turn_deg` call per
drawn vertex for a line. At a corner the engine takes both bearings
in one local frame and shifts their signed difference by a half turn.
It uses pinned `libm::atan2` on whole micrometre components. Only the
first copy of a repeated vertex looks ahead. If distinct coordinates
lose their direction on the grid, the line gives a gap. The walk takes
linear time and stores the results in the rule.

With the default native step budget, the sharpest-bend rule passed
110,000 straight corners on a drawn line and 100,000 on a line built
with `line_through`. The page agreed for all three languages. These
counts describe the tested walks. Other rule work uses the same budget.

On 6,144 sampled corners, the absolute turns agreed bit for bit across
the six runs. Each was within 10⁻¹³° of a 60-digit reference using the
same micrometre grid. That comparison excludes the effect of rounding
the original coordinates to the grid.
See [the sign convention and grid estimates](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#turns-at-corners).

## Does a strip enclose one area?

The park's `strip_crossings(left, right)` walks the left side, joins the ends, walks the right side back and joins the starts. Draw both from the same end. Opposite directions can make the joins cross. The measurement never swaps ends or pairs distances, however unequal the sides.

Both sides and both joins use one judgement plane, falling back to the left start if it is over 20 km from home. Keep every point within 20 km of that start. A side of two equal points is invalid on the map. A side with no plan extent or an outline beyond that reach gives `too_short`.

A join of zero length disappears. Neighbours can share a corner, including at the start. The turn-back rule above still applies. Other touches and crossings count, including overlaps and identical sides. Each map position comes once, in order of first encounter. An empty list means one simple area of positive size. A flat outline has to double back.

Rule authors can build that same outline directly with Python
`line_through(places)`, TypeScript `lineThrough(places)` or Rust
`line_through(places)?`. The [walk example](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/walk_outline.py)
keeps all bends. [The middle](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/walk_middle.py)
puts a finding on a join between two interpolated places. Each append
copies a map position and its optional height. The plan grid must
distinguish at least two places. Check each kerb too, since even a
collapsed side can leave a simple triangle. An unknown height keeps its
source through another join, so a gap can identify the kerb that needs
a survey. The handles expire at the next judgement. The report and
kept run retain the route of a finding. A saved reading also keeps
its route in case a new limit turns a pass into a finding.

Rust's `AnyLine::through` still uses `line_add`, one call per place.
It accepts a path that collapses to one point. Its pins have no route
and a missing height names the first judged thing. That keeps both
the evidence and the cost of 0.1.0, even when a new rule calls an old
measurement. Use `line_through` for the checked path above.

For a single segment a measurement could call `crossings(AnyLine::through([a, b])?, line)`. That leaves each author to check both joins against both sides and each other, discard ordinary corners and sort out repeats. The [park measurement](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/measures/lib.rs) makes one closed line and asks `own_crossings` once.

The [test](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_strip.py) compares every pin with a slow scan of all edge pairs. On the long straight example, the warm Python call took 5.5 ms for 10,000 positions per side and 54 ms for 100,000. These are medians of 11 calls on an open map, in CPU time. Folded lines with many overlapping edges can take longer.

### Large outlines and the native step limit

Under the default budgets the native host allows five billion steps
per call and charges 5,000 steps for each core word. The page has no
host fuel limit. Both hosts enforce the compiled rule's own limits.
Compiled Python and TypeScript can append up to 256 consecutive place
handles from a list in one `line_extend` call. A generator appends each
place before asking for the next, so it stops at the first failure.
The checked constructors ask `line_has_extent` once after the last
append. The engine compares projected positions until one differs
from the first. A long run of repeats costs no extra host calls.

For a crossing on the last edge, draw 180,000 points per kerb. Starting
at `i = 0`, use `[0, 800*i]` on the left and `[10000, 800*i]` on the right
in nanodegrees. Change the last right longitude to −10000. For a single
drawing, follow the left, the right backwards and the first left point
again. Supply `null` heights where the schema takes them.

On main at `954d37f`, both hosts found one crossing at `[0, 143998800]`
with `chute.turns` on the drawing and `post.strip` on the two sides.
For `walk.outline`, Python, TypeScript and Rust gave that pin and all
360,001 route vertices on both hosts.

A separate compiled Python rule on main measured the distance from
each of the first 10,000 right-hand points to the saved start, 60 times.
With `places()` outside the loop both hosts counted 600,000 visits.
Reading `places()` afresh each time exhausted native fuel. The page
finished. Rebuilding the line with `line_through` and measuring its
length 60 times finished on both hosts with either placement of `places()`.

For the Rust check, save 9,999 places at `[0, 0]` and one at `[800, 0]`
in nanodegrees. Rebuild the line from that list 60 times, counting
positive lengths. Both `AnyLine::through` and `line_through` returned
60 on the native host and the page with the default budgets.

## Area inside a border

For a simple ring the engine sums signed triangle areas in whole square micrometers before dividing. It recognizes convex rings by their turns and how many times their direction goes round. For other long rings, groups of successive edges share boxes so the crossing search can skip distant groups.

If the outline touches or crosses itself, it cuts the plane into horizontal bands at every corner and crossing. A cut considers only the edges that reach its band. Within a band, each filled interval widens or narrows at a constant rate. The engine keeps the band levels and cut positions as exact fractions, so coincident edges cancel even when one has extra drawn positions. It multiplies each interval’s middle width by the band height to get its area.

See `membership_uses_the_area_plane_in_every_judgement` and `size_counts_the_same_inside_as_membership` in [tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/tests.rs).

## Survey outlines

A survey can reach 600 km from its first corner. Each pair of corners and the center of Earth define a plane. Its shorter arc on WGS84 projects to a straight segment when viewed from the center. This works across 180° and around a pole. The engine indexes those segments by horizontal band and marks interior cells of a grid for detailed outlines.

For a search near an edge the engine bounds how far the arc can bow from its chord in the search plane. It splits the arc where the difference could change the result. A gap remains if it cannot prove clearance at millimeter precision. See [the bounds and measurements](https://github.com/eddieland/loxodrome-rs/blob/main/docs/coverage.md) and [[Missing values]].

## A map is tables of numbers

Each thing has a number. Each kind has a table with a column for each property ([`map.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/map.rs)). A text is a number too, by its place in a list. So a rule asks with numbers and gets numbers, and nothing has to be copied into the memory of a module.

**Not known and none have values of their own in each column.** For a number they are NaN and infinity. For a link, "not known" is a count that no thing can have, and none is a count of 0. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-word-gives) says what a rule gets for them.

The general reader is `edit` in [`rows.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rows.rs). A new map is an edit of an empty one. An edit first looks at everything, and only then changes something, so one that is refused leaves the map as it was. A changed row replaces the old row. An omitted field becomes unknown. The test `a_map_that_was_edited_is_like_a_new_one` holds the two together.

The native host can also read large mixed snapshots in JSON batches and
[packed
frames](https://github.com/eddieland/loxodrome-rs/blob/main/docs/tables.md#packed-snapshots-for-the-native-judge)
directly into the same columns. A batch keeps its defects under the original
row numbers. Late units or an id on two rows need a second look: the host
scans the text for units and ids and reads it again. The general reader is
left for a map that is refused as a whole, where it finds the reason. The test
`damaged_maps_read_the_same_in_batches` holds the two readers together. Each
checked grid coordinate occupies five bytes. Earth-centred coordinates retain
their full precision. Ids and texts each use a contiguous string with end
offsets and a lookup table. A shared map has one spatial tree and separate
temporary lines and projection caches for each worker.

With `LOX_PAGING=always` the host keeps these columns in scratch files
([`paged.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/judging/paged.rs)).
Its allocator maps a file for each allocation of 1 MiB or more on the thread
that reads the map, so the engine reads the same slices and knows nothing of
it. A block that outlives the run becomes a private view of its file. Nothing
is copied, and a forked child has its own. The general reader makes many small
allocations instead, which stay in memory. See [how to use
it](https://github.com/eddieland/loxodrome-rs/blob/main/docs/large-maps.md#when-the-map-is-larger-than-the-memory).

A row can give `2000`, `2000.0` or `2e3` for a height, coordinate or count. Both the streaming line reader and the general reader check for a whole value with magnitude below 2^53 before converting it. The schema gives the survey unit. In `mm`, a height of `2000.5` breaks the survey. Use `um` and rescale the heights or round before import. When streaming fails, the general reader checks for repeated keys and identifies the problem in the original row.

**A damaged survey still has a plan.** A bad height or a missing required whole number gives one schema finding and blocks reads of that promise. A bad choice, unknown property, invalid shape or quantity with no unit rejects the row and contributes a schema finding. A required forward link without a written id rejects the row with `schema.required_link`. A destination of the wrong kind rejects its source. An absent destination leaves the source and its written entries in place. A rule can still count entries or judge the other links. Following the missing link needs the destination tables and their coverage. Only global evidence of absence gives `schema.missing_target`. Every claimant to a repeated id loses it, even across kinds. The order of the tables cannot establish which one was intended. A link to a rejected id stays unresolved.

The engine keeps each rejected row's kind, id, usable positions and known links apart from the live columns. `subjects` includes those ids so that a rule gets a gap even when its first row is missing. See [[Missing values]] and [[Judging in pieces]]. Invalid JSON, a malformed table or header, or an unknown kind refuses the map. [[Hosts]] describes the fatal report and exit statuses.

**A link that is turned around** is not in the data. The engine works it out after each edit. The ordinary reverse list holds distinct sources in ascending map ID byte order. The engine also groups the original pairs by target before sorting and deduplicating. `incoming` reads that second index, one source per entry in concrete kind number, live row and list order. Changes to either index invalidate the target. Both reads need the same evidence. An omitted list can give `unknown_incoming` even in [[Judging in pieces]].

## Words

[Text tests](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#text-tests)
borrow map strings by number and resolve negative literal numbers in the
current rule. The engine checks both UTF-8 lengths before comparing.
An operand over 4096 bytes leaves a gap even if the rule ignores the result.

A rule asks the engine with words, such as `place_distance` or `line_length`. [`session.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/session.rs) lists them once, in `each_word`, and each host links that list. A word takes and gives only numbers.

A rule holds numbers for places, lists and reasons in temporary storage. The engine clears the storage at the next judgement and keeps numbering forward. So a rule that kept a number from an earlier judgement finds nothing there. If the numbers began again at 0, it would find something else, and nobody would see the fault.

A measurement that cannot know says why with `unknown`. Words such as `crossings` leave a reason by themselves, and `why` gives its number. A word that reads a property gives only NaN or -1. So a reason can go through a measurement and a rule and arrive in the report as it was.

For a schema helper or measurement, see [[Schema]]. To add a **core word**, write it into `each_word` and say in [`words.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/words.rs) of the profiler what it is for. A word that [`engine.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/engine.toml) declares is printed for each language. Any other one needs a place in each library. The profiler checks `each_word_of_the_engine_is_explained`. If a word changes its meaning, `words_of_core` goes up, and every module that was built before is refused.

## Nearest on a line

When a rule asks from each position of one line about another, [`measure.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/measure.rs) keeps the last long line in the plane that projected it. An edit clears it. A different plane needs a new projection, including when a place is too far from home. Short lines and lines made by a rule use the direct search. A made line can still grow.

A box surrounds each group of eight edges. The last winning edge gives a first distance from the new place. A box farther than that on either axis cannot win. Every edge still in question is measured as before. At equal unrounded distances in this plane the first edge drawn wins, even if the search began elsewhere. Turning an example can break that equality. For display, `nearest_pin` makes a second pass in drawing order up to the winning edge. It takes the first projection within about a third of a millimetre of the minimum. An edge within the 0.32 mm cutoff always counts, and rounding can admit one just beyond it. All languages agree on the native host and the page. Measure to the drawing separately. See [equal distances](https://github.com/eddieland/loxodrome-rs/blob/main/docs/nearest.md). The test `boxes_choose_the_same_place_as_all_edges` compares the position, edge and exact fraction with a full search.

## What is near

[`nearby.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/nearby.rs) puts a box in space around each thing, and the boxes into a tree. The tree is built when somebody asks for the first time, and thrown away by each edit. It only says what could be near. How far that really is, a plane says.

Use `place.distance_to(frame)` or `one.distance_to(other)` for the distance used by a search around that place or drawing. An area includes its interior. Use `border_distance(area, place)` for the outline alone. The measurement never rounds a foot to a place. [The threshold tests](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/geometry_tests/distance.rs) check 100,000 pairs including the date line and both poles.

[The search](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/session/geometry.rs) orders matches by distance and then id. A search from a place includes the thing it lies on if its kind matches. A search from a thing excludes that thing. See `the_nearest_things_come_first` and `a_place_finds_what_it_is_on_also_between_two_positions` in [geometry_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/geometry_tests.rs).

A rule declares `reach` up to 20 km. The engine uses it to find which judgements an edit could affect. The planner also needs it to supply nearby rows. Count from what is judged, including when a link leads to the search origin. Asking for a larger radius than declared stops the rule. If the requested radius fits but the linked origin is too far away, expect `beyond_reach`. See `how_far_a_rule_looks_counts_from_what_is_judged`.

A search from a linked area must fit around its whole inside. A hole in what is judged can touch that area’s border at all its corners. Between each pair of successive heights of corners and crossings, the edges stay in order. A horizontal cut there shows which intervals lie inside each area by the even-odd rule. The engine also checks the drawn border, including edges drawn twice. If it cannot establish coverage within the remaining reach, it gives `beyond_reach`.

## Lines that are not on the map

A measurement can put places together to a line ([`made.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/made.rs)). Its number begins at 2^30, where no thing has one, so each word can tell the two apart. The line expires at the next judgement. A nearby search from the line or any place on it stops the rule, including an optional search. Use the original drawings for searches. A pin on a join adds no subjects to a finding.

## Values along a line

For minima between drawn places, ties, corners, error and cost, see [[Along a line]]. The entry point is [along.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along.rs).
