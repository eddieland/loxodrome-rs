# Engine

The crate `engine/` holds a map and measures on it. It has no kind of thing, no rule and no limit of its own: those come from the [[Schema]] and from what a rule says about itself. What it does around a rule is on the page [[Rules]].

It is built three times from the same source: into the native host, into the library for Python, and as WebAssembly for a page.

## Positions are whole numbers

A position is a latitude and a longitude in units of 10⁻⁹ degrees, as whole numbers of 64 bits ([`grid.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/grid.rs)). One of latitude is about 0.11 mm. The map stores signed 64-bit whole micrometers. It reads `heights_um` directly and scales legacy `heights_mm` by 1000. The [range and ground spacing](https://github.com/eddieland/loxodrome-rs/blob/main/docs/heights.md) keep every drawn height and difference exact in a rule. So Python and a browser read the same position, and nothing depends on how a language reads a decimal number.

Sine, cosine and arc tangent come from the crate `libm` at one pinned version, and not from the computer. Another version could change the last bit, and with it a verdict at the edge of a limit. So the pin is part of what the engine promises.

## Space first, then a plane

[`frame.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/frame.rs) turns each position into a point in space, on the ellipsoid of WGS84. From there on no longitude is left. So neither a pole nor the line where the date changes is a special case for what measures. Only the check of a row, the drawing of an example and the way back to latitude and longitude ask for them.

To measure, the engine lays a plane on the ellipsoid and puts the points on it, in whole micrometers. Distances, crossings and what is near share one plane in a judgement. It touches at the first position of what is judged, or at the first place asked about if that has none. If something lies more than 20 km from there, it gets a plane of its own. If two places are more than 20 km apart, their distance is the straight line through the Earth. A length adds up straight lines in space, and a direction takes a plane of its own. Membership and size both use the plane at the first position of the area.

- **A plane shortens a length** by a few parts in 1,000,000 at 20 km from where it touches. That is why no thing on a map may reach farther than 20 km from its first position. A row that does is left out, and stands in `problems`.
- A place between vertices takes its height in proportion along the edge, including the closing edge of a ring. A temporary line keeps that measured value as a double, even a fraction of a micrometer. Profiles use the same heights.
- **Heights do not count** in a distance, a length or an area. All of these are as seen from above. A line drawn straight up can touch another line or a border at its one position. The contact on the upright line has its first height.
- **A place between two positions** is worked out on the straight line in space, and then put on the ellipsoid. To take the middle of two latitudes and longitudes instead would be off by meters on a long line, and by more near a pole.

`place_along` adds the lengths from the start in the same order as `line_length` and `length_before`. Feeding the length back finds the end even after many trips over the same ground. An exact accumulated length takes precedence over the one-micrometer tolerance, even when two drawn positions are closer than that.

The test `agrees_with_the_geodesic_kernel_at_every_latitude` compares short distances with [[Distances]]. `stays_on_the_chord_everywhere` looks at the places between.

Whether a place lies in an area, and whether two lines cross, is worked out with whole numbers of 128 bits. That is exact, so there is no small number to choose for "almost". The border belongs to the area. For membership and size, the engine uses the **even-odd rule**. Crossing an edge changes inside to outside or outside to inside. Two loops drawn in opposite directions can both add to the size. Drawing the same loop twice leaves only the border.

For a simple ring the engine sums signed triangle areas in whole square micrometers before dividing. It recognizes convex rings by their turns and how many times their direction goes round. For other long rings, groups of successive edges share boxes so the crossing search can skip distant groups. If the outline touches or crosses itself, it cuts the plane into horizontal bands at every corner and crossing. A cut considers only the edges that reach its band. Within a band, each filled interval widens or narrows at a constant rate. The engine keeps the band levels and cut positions as exact fractions, so coincident edges cancel even when one has extra drawn positions. It multiplies each interval’s middle width by the band height to get its area.
The positions themselves lie on a grid. A line that is meant to end on another one can miss it by 0.1 mm.

## A map is tables of numbers

Each thing has a number. Each kind has a table with a column for each property ([`map.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/map.rs)). A text is a number too, by its place in a list. So a rule asks with numbers and gets numbers, and nothing has to be copied into the memory of a module.

**Not known and none have values of their own in each column.** For a number they are NaN and infinity. For a link, "not known" is a count that no thing can have, and none is a count of 0. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-word-gives) says what a rule gets for them.

Rows come in through one door, `edit` in [`rows.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rows.rs). A new map is an edit of an empty one. An edit first looks at everything, and only then changes something, so one that is refused leaves the map as it was. What a changed row does not say is not known from then on: the old value does not stay. The test `a_map_that_was_edited_is_like_a_new_one` holds the two together.

The reader takes each position straight from JSON as a pair of integers, and each height as an integer too. The schema decides what the other values mean. If the shape of the input gets in the way, it reads the original JSON again to name the same first problem and let the last of two repeated keys stand.

**A row whose form is wrong refuses the whole edit**: a property that is not in the schema, a quantity without a unit, an id that is there twice. A row whose positions cannot be is left out, and a text that the schema does not know counts as not known. Both stand in `problems`. A link to a thing that was left out stays, so that the rule gets `missing_thing` and does not take the link for none.

**A link that is turned around** is not in the data. The engine works it out after each edit. Here is a gap that you should know: if a frame does not say which posts carry it, nobody can count it at the posts. So the list of what a post carries is too short, and nothing says so.

## Words

A rule asks the engine with words, such as `place_distance` or `line_length`. [`session.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/session.rs) lists them once, in `each_word`, and each host links that list. A word takes and gives only numbers.

Places, lists and reasons lie on shelves in the engine, and a rule has their numbers. The shelves are cleared when a judgement begins, but the numbers go on. So a rule that kept a number from an earlier judgement finds nothing there. If the numbers began again at 0, it would find something else, and nobody would see the fault.

A measurement that cannot know says why with `unknown`. Words such as `crossings` leave a reason by themselves, and `why` gives its number. A word that reads a property gives only NaN or -1. So a reason can go through a measurement and a rule and arrive in the report as it was.

To add a word, write it into `each_word` and say in [`words.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/words.rs) of the profiler what it is for. A word that [`engine.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/engine.toml) declares is printed for each language. Any other one needs a place in each library. If a word changes its meaning, `words_of_core` goes up, and every module that was built before is refused.

## Nearest on a line

When a rule asks from each position of one line about another, [`measure.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/measure.rs) keeps the last long line in the plane that projected it. An edit clears it. A different plane needs a new projection, including when a place is too far from home. Short lines and lines made by a rule use the direct search. A made line can still grow.

A box surrounds each group of eight edges. The last winning edge gives a first distance from the new place. A box farther than that on either axis cannot win. Every edge still in question is measured as before. At equal distances the first edge drawn wins, even if the search began elsewhere. The test `boxes_choose_the_same_place_as_all_edges` compares the position, edge and exact fraction with a full search.

## What is near

[`nearby.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/nearby.rs) puts a box in space around each thing, and the boxes into a tree. The tree is built when somebody asks for the first time, and thrown away by each edit. It only says what could be near. How far that really is, a plane says.

A rule says with `reach` how far it looks, up to 20 km, and the engine stops it if it looks farther. That is not for the search, which would find the thing anyway. It is for edits: after a post was moved, the engine can say which things could have seen it, and only those are judged again. Without a promise it would have to be all of them. So the reach counts from what is judged, and from a thing that a link leads to only the rest is left. The test `how_far_a_rule_looks_counts_from_what_is_judged` shows both.

A search from a linked area must fit around its whole inside. A hole in what is judged can touch that area’s border at all its corners. Between each pair of successive heights of corners and crossings, the edges stay in order. A horizontal cut there shows which intervals lie inside each area by the even-odd rule. The engine also checks the drawn border, including edges drawn twice. If it cannot establish coverage within the remaining reach, it gives `beyond_reach`.

## Lines that are not on the map

A measurement can put places together to a line ([`made.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/made.rs)). Its number begins at 2^30, where no thing has one, so each word can tell the two apart. Such a line is gone at the next judgement, and `near` does not look around it. A place on it belongs to the thing that it was taken from, so a finding still names something with an id.

## Values along a line

[`along.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along.rs) measures along a chain of lines. A chain is in the given order. Adjacent ends must have the same map position. Try the first line as drawn and then reversed, turning each later line to meet it. A single first bank starts as drawn. Turn the whole second chain if that lowers the sum of the two end chords. At a tie with distinct ends on both sides, pair the smaller ends in latitude then longitude order. A closed side starts at its first drawn position. When both sides are closed, keep their directions. If only the first side is closed, start the second at its greater end. If only the second side is closed, reverse it when the first starts at its smaller end.

Add the chord lengths of each bank separately. The first sets the distances along the walk. Use one plane at the start of the first bank, with all positions within 20 km of it. Each projected coordinate rounds to a micrometer. Between positions interpolate in this plane. The measured gap uses these coordinates directly. A displayed place is at the same fraction on its Earth chord, moved onto the ellipsoid and rounded to the map grid. Moving back onto the ellipsoid can shift it in the measuring plane. A remeasurement can also use a different plane. In one test a 19 km bank faced an edge 0.25 mm long. Remeasuring the nearest reading at 17.1 km differed by 22.2 mm. Use the profile's value for the comparison.

### Where a piece ends

**Paired gap** takes the same fraction *s/L* along the second bank at distance *s* out of *L* on the first. Merge the two sets of fractions in order. This takes linear time and space. A detour on the right moves every match except the ends.

**Nearest gap** takes the least distance to the entire second bank, even when the walk is shortened. Its value is continuous. The place that gives it can jump from one arm to another. Exchanging banks preserves the minimum over the whole walk in the same plane, but can change the maximum, mean and share.

On each edge of the walk, [`nearest.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along/nearest.rs) projects the moving place onto each candidate segment. Split where the projection reaches either end. Outside, use the displacement to the fixed tip. Inside, use the signed perpendicular distance. Each squared distance is quadratic in the fraction along the walk edge.

Merge two such lists by keeping the lower curve on each overlap. Solve the difference of the quadratics for **both** roots inside. The lesser distance can switch twice. A switch can be a maximum, even halfway between drawn positions. Give a shared tip one identity and prefer its own segment's perpendicular wherever that foot is inside. At a switch show the incoming match. For equal curves over a stretch prefer the earlier feature of the oriented second chain.

A balanced tree of boxes around consecutive runs of the second bank saves most comparisons on an ordinary stream. Visit the nearer box first. Distance to a single segment is convex along the walk edge. The larger of its two end distances therefore bounds the nearest distance everywhere on that edge. Round this bound outwards and skip a box only when its distance from the walk edge's box exceeds it. Deep folds and overlapping boxes can still require every pair of edges. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#profiles-along-lines) counts the search and limits the pieces.

### What a piece gives

Between consecutive breaks the displacement is **a + t d** for *t* from 0 to 1. This gives the entire curve, including when the banks cross.

* Its length is convex. The maximum is at an end. Also test the minimum at **−(a · d)/(d · d)** if inside. Compare the unrounded values in order, keeping the first at equality. There is no sampling step. Rounding projected vertices contributes at most √2 µm to a distance at fixed fractions, hence also to the minimum over the second bank. This bounds coordinate rounding in this plane alone, including the length-weighted mean with those same fractions and weights. The calculations use binary64. The profile has no stated geodesic error bound. Nearly tied places can change order. Even a small error near the threshold can change the full share if a long part lies at the limit.
* To find how much is below a limit, intersect the displacement segment with the open disk of that radius. A constant part at the limit counts for nothing. Weight each fraction by its length on the first bank.
* In axes along and across **d**, integrate **√(x² + h²)** at constant offset *h*. [`curve.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/along/curve.rs) uses the sum of the two radii to avoid subtracting near-equal primitives. The inverse hyperbolic tangent comes from pinned `libm`. The derivative increases on each piece, so both end slopes suffice for its greatest magnitude.
* Heights and signed height differences are affine. The mean on a piece is the average of its ends. A vertical jump gives no single height. A missing height matters only on a piece the question needs. A rate looks ahead at a bend or switch and back at the end of a stretch.

A profile belongs to one judgement. All input lines count as reads for edits. Sections share the same edges, retaining the line, index and direction for each witness. A spot uses binary search. One walk gives the extremes, mean and largest absolute rate. Later questions use that summary. A new threshold or a request for all readings walks the selected pieces again. A repeat of the last whole profile on unchanged map lines reuses it when the field and both lists match. Keep the profile to reuse it across other calls. A line made by a measurement can grow, so asking anew always rebuilds it.

Run `make bench-along` for [the comparison with the vertex loop](https://github.com/eddieland/loxodrome-rs/tree/main/bench/along).
