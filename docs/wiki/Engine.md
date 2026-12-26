# Engine

The crate `engine/` holds a map and measures on it. It has no kind of thing, no rule and no limit of its own: those come from the [[Schema]] and from what a rule says about itself. What it does around a rule is on the page [[Rules]].

It is built three times from the same source: into the native host, into the library for Python, and as WebAssembly for a page.

## Positions are whole numbers

A position is a latitude and a longitude in billionths of a degree, as whole numbers of 64 bits ([`grid.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/grid.rs)). One of latitude is about 0.11 mm. A height is a whole number of millimeters. So Python and a browser read the same position, and nothing depends on how a language reads a decimal number.

Sine, cosine and arc tangent come from the crate `libm` at one pinned version, and not from the computer. Another version could change the last bit, and with it a verdict at the edge of a limit. So the pin is part of what the engine promises.

## Space first, then a plane

[`frame.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/frame.rs) turns each position into a point in space, on the ellipsoid of WGS84. From there on no longitude is left. So neither a pole nor the line where the date changes is a special case for what measures. Only the check of a row, the drawing of an example and the way back to latitude and longitude ask for them.

To measure, the engine lays a plane on the ellipsoid and puts the points on it, in whole micrometers. Distances, crossings and what is near share one plane in a judgement. It touches at the first position of what is judged, or at the first place asked about if that has none. If something lies more than 20 km from there, it gets a plane of its own. If two places are more than 20 km apart, their distance is the straight line through the Earth. A length adds up straight lines in space, and a direction takes a plane of its own. Membership and size both use the plane at the first position of the area.

- **A plane shortens a length** by a few parts in a million at 20 km from where it touches. That is why no thing on a map may reach farther than 20 km from its first position. A row that does is left out, and stands in `problems`.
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
