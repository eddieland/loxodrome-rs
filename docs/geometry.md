# A surveyed slide in the park

For [schema declarations](#what-there-is-on-a-map), [map rows and edits](#a-map) or [measurements](#what-the-engine-measures), see below.

Create a Python package `park/` with empty `__init__.py` files in it and in
`park/rules/`. Work in its parent directory. Put this in `park/schema.toml`.

```toml
name = "park"
version = 2
crs = "OGC:CRS84"

[kind.Chute]
about = "A slide in the park."

[kind.Chute.run]
about = "From the platform down to the sand."
holds = "line_z"
required = true
unit = "mm"
datum = "park-bench-1"
severity = "error"
height_severity = "warning"
```

Choose a property name such as `run`. One kind has room for one drawing, including
any it inherits. Each kind and property needs an `about`. The file's version
is yours. The compiler writes layout 3. Use the same vertical datum for the
park, with whole heights in `m`, `mm` or `um`. The range in mm is −2147483648
through 2147483647. The engine does no datum conversion.

Put this in `park/data/park.json`. Every map and edit needs the same
`crs`. The table name is the class name in snake_case. Use unique string ids.

```json
{"crs":"OGC:CRS84","chute":[
  {"id":"west","run":[[2000000000,51000000000,900],[2000030000,51000000000,50]]}
]}
```

Positions give **longitude, latitude** in integer billionths of a degree.
Use at least two distinct positions for a line. Keep longitude in [−180°, 180°)
and latitude in [−90°, 90°]. Use longitude zero at a pole. Keep all vertices
within 20 km of the first. In Python, `position()` checks the combined east
and north offset against the same 20 km bound. An omitted or different
coordinate system refuses the map. [Flat coordinates](flat-maps.md) are planned, not built.

| holds | data for one vertex | type of a height in Python |
| --- | --- | --- |
| line | [longitude, latitude] | no height method |
| line_z | [longitude, latitude, height] | int |
| line_maybe_z | [longitude, latitude, height or null] | int or None |

Omit unit, datum and height_severity on a plain line. A `point` takes one
pair and has `place()`. A `polygon` takes `{"shell":[[0,0],[20000,0],[0,20000]]}`
and has `holds(place)` and `square_meters()`. See [optional drawings](#optional-drawings)
for a park still being surveyed.

Write `park/rules/chute_drop.py`. The module name matches the rule id with
dots replaced by underscores. The checker generates `park/kinds.py` for you.

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from park.kinds import Chute


@rule(
    "chute.drop",
    version=1,
    severity="error",
    limit=AtMost("max_drop_um", value=800000, why="One platform step"),
)
def chute_drop(chute: Chute) -> Measured:
    """The fall down a park slide stays small."""
    run = chute.run
    return Measured(run.start().height_um() - run.end().height_um()).at(run.end())


EXAMPLES = [
    Example("At the limit", [draw(Chute, "C", run=[[0, 0, 800], [2, 0, 0]])]),
    Example("One mm over", [draw(Chute, "C", run=[[0, 0, 801], [2, 0, 0]])], fails("C", 801000, at=(2, 0))),
]
```

Examples use **meters east and north** on the park drawing and the declared
unit for the third coordinate. Include a pass and a failure. The failure
gives the measured value and the pin in drawing meters. `height_um()` always
returns micrometers. For a place between vertices use `run.height_at(place)`
for a Length, or `run.heightAt(place)` in TypeScript. A missing sample
needed for interpolation gives a gap. The place must belong to this survey.
Use `run.knows_height(place)` in Python or Rust, `run.knowsHeight(place)`
in TypeScript, to check first. Zero is a known height. At an original
vertex only that observation matters. Between vertices both must be
known. A rejected survey still has its schema finding. The probe alone
adds no gap. See [two crossings](../tests/park/rules/chute_surveys.py).
A `whole number` property can also use `required = true` and `severity`.
A missing required number gives `schema.required`. `length()` gives a Length measured in plan.

Run `lox check park`, then `lox try park/rules/chute_drop.py --map park/data/park.json`.
For the map here, expect one failure on west at 850000 um against a limit of
800000 um. A successful check of the rule exits with status 0, even when
`lox try` finds a slide over the limit.
In a checkout prefix each command with `uv run`. Rust uses
`chute.run().start().height_um()`, TypeScript `chute.run.start().heightUm()`.
Their optional values use Option and null. The compiler takes the reads
from the rule. A branch that skips a broken height can still measure length.

A broken survey gives one `schema.height` finding per slide. A blocked
judgement has a gap whose `cause` is that finding's key. If a required drawing
is missing or unusable, `schema.geometry` names the thing to fix and every
applicable rule gives it a linked gap, even a rule that reads only a number.
Both severities default to error. Changing severity leaves the gap in place.
For a temporary exception in a profile, write

```toml
["schema.height"]
severity = "warning"
why = "Survey in progress"
[["schema.height".except]]
where = { kind = "chute", id = "west", property = "run" }
severity = "info"
why = "West is fenced off"
```

## Optional drawings

With `required = false`, pass the **thing** to plan operations such as
`place_along(edging, m(1))` and `nearest_gap(edging, other)`.
A point still has `place()` and an area still has `holds(spot)`.
Without a drawing these reads give a `missing_value` gap naming the
property on the judged thing or the id of another thing.

| Row | `is_drawn(bench)` | `bench.knows(Bench.geometry)` | `bench.geometry` |
| --- | --- | --- | --- |
| Drawing supplied | True | True | A view |
| Drawing omitted | False | False | Gap |
| Explicit null | False | True | None |

Use `is_drawn` from `loxodrome.rules` or Rust's `loxodrome_rules`,
and `isDrawn` in TypeScript, when another source can answer the question.
For a named view, narrow `None`, `null` or Rust's `Option` before use.
A plan with unknown heights is drawn. Only a measurement that needs a
missing sample gives `missing_height`. A pass needs no location. For a
finding on an undrawn thing, give another place with `.at(spot)` or
the missing pin gives a gap naming the drawing. When no kind in the key
declares geometry, the same default gives a finding with `no_place: true`.
Both answers keep places from `.show(...)` in `shown`. Use `.at(spot)`
to make one of those places the pin.

A row with no position, including an explicit null, could be closer
than **any** known neighbour. Both `near` and `near_if_covered` return
the drawn matches. A breach stands. A would-be pass or an empty
return gives a `missing_value` gap naming one unlocated row.
For a minimum count, “0, at least 1” can stand because the rule counts
only the matches found, even if an unlocated row might have been nearby.
Use `near_drawn` (`nearDrawn` in TypeScript) only for a rule about
the drawn subset. All three need a located centre, a supplied table
and enough coverage. A coverage window cannot locate an undrawn thing.
A piece carries one witness for each affected table, regardless of distance.
Links in either direction and their counts still include undrawn things.
So does `incoming`, in source order and with repeats.

Suppose post P supports seats A and B. Inside `emit(seat, ...)`, a search
affects just that seat. If A lies on a tag and B has no drawing, keep
the finding on P@A and give a gap on P@B. This holds even if the rule
takes `seat.place()` before calling `emit`. All three searches need a centre.
If the rule instead shares one incomplete search among several emissions,
keep their breaches and replace their passes with one gap on P.

See [edging](../tests/survey/rules/edging_close.py),
[benches on lawns](../tests/survey/rules/bench_lawn.py),
[surveyed benches only](../tests/survey/rules/bench_drawn.py) and
[a separate height survey](../tests/survey/rules/walk_peak.py).

## What there is on a map

Use format 4 for rules and format 3 for the schema layout and measurements. See the [earlier layout 2 benchmarks](../bench/lines/README.md) for the park verdicts and the 100,000-line comparison with main.

[`schema.toml`](../example/playground/schema.toml) has a table for each kind of thing and for each property. This smaller schema replaces seat count and age group with an optional height.

```toml
name = "playground"
version = 1
crs = "OGC:CRS84"

[kind.Swing]
about = "A frame with seats that hang from its beam."

[kind.Swing.geometry]
holds = "line"
required = true
about = "The beam, from post to post."

[kind.Swing.height]
holds = "Length"             # or text, number, whole number, yes or no, or a quantity of your own
unit = "m"                   # the one that people see. Every quantity needs it
may_be_none = true           # it can have none, which is an answer
about = "From the ground to the beam. None: it hangs from a tree."
```

- Without `may_be_none`, a value that is missing means that nobody knows it, and a rule that reads it gives no verdict.
- `choice = ["wood", "steel"]` in place of `holds`: one of these texts.
- `link = "Swing"` or `links = "Swing"`: one or several things of a kind. Use `required = true` to reject rows without a written id. A list's `at_least = 1` alone gives a gap only on a read. See [the first kerb](../RULES.md#links-and-searches). `reverse = "swing"` below `links`: a link of the other kind from its other end, which the data does not have.
- Use current names in maps and profiles. When names change, update the data and rebuild the layout and modules together.
- `[quantity.Angle]` supplies degrees and millidegrees for [turns at corners](#turns-at-corners).
- `[quantity.Weight]` with `units = { g = 1, kg = 1000 }`: a quantity of your own. The smallest unit counts 1.
- There is no value for a day. Take a whole number that counts from a fixed day, and not 20261225: then two of them can be subtracted. A rule does not know today either, so a thing on the map has to say it.
- **What is measured again and again is two kinds**: the thing, and one for each time, with a link to the thing. With links only to the time before, nobody sees that the last one is missing.
- `limits_by = ["age_group"]` on top: a rule may have another limit for one age group. For an optional choice or link, `where = { age_group = false }` selects an explicit null.

`kinds.py` beside it is printed from it by `lox check`, so run that after a change. In the checkout a page is built with the schema and the modules: `make page` after a change of either. Never change or commit `kinds.py`.

The loader refreshes `kinds.py` when its contents match the SHA-256
digest in its header or the receipt in `__pycache__`. In a fresh checkout
a file from 0.1.0 has neither. The loader compares the entire file with
what 0.1.0 would have printed for the current schema. Both checks allow
a checkout with CRLF throughout. A changed description alone can prevent
a match. If unsure, the loader leaves the file alone.
Close editors and stop other writers before generation. Refresh needs
exclusive access and a writable file. Each refresh keeps the old file
in `__pycache__/kinds-*/original` until cache cleanup. Look there for
late saves before clearing the cache. This cannot coordinate other
writers or make the source and cache changes atomic across a crash.
Without folder locks, as on Windows and some network drives, two runs that
refresh an old file together can stop one of them. Run it again.
Move the old file to a safe unused name outside the rules folder, run
`lox check <folder>` again and compare the two before discarding anything.

What rules ask again and again is a function beside them, as in [`words.py`](../example/playground/words.py), [`words.rs`](../example/playground/words.rs) and [`words.ts`](../example/playground/words.ts).

### What a reverse list holds

With `links = "Walk"` on `Walk.next` and `links = "Walk"`, `reverse = "next"`
on `Walk.after`, supply only `next` in the rows. Give every walk a list,
even if it is empty. Read these examples by map ID.

- A writes `next = ["B", "B"]`. A.next gives B twice in written order.
  B.after gives A once. Its length counts distinct sources.
- Write rows Z, A, X. Both Z and A name X. X.after gives A then Z.
  The engine sorts by ascending map ID bytes, including any table prefix.
  Renaming Z to 0 changes the first source. Swapping rows does not.

To count links instead, import `incoming` from your rule library. It gives
the source once per matching entry in the forward field. B gets `[A, A]`
and X gets `[Z, A]`. It also works when the forward field is a single link.
The result contains things, with no separate edge ID or list index.

| Rule | Every occurrence | Distinct sources |
| --- | --- | --- |
| [Python](../tests/park/rules/post_entries.py) | `incoming(walk, Walk.after)` | `walk.after` |
| [TypeScript](../tests/park/rules/post_entries.ts) | `incoming(walk, Walk.after)` | `walk.after` |
| [Rust](../tests/park/rules/post_entries.rs) | `incoming(walk, Walk::AFTER)?` | `walk.after()?` |

### When siblings share a forward field

Suppose Net and Slide inherit `Frame.posts`. In 0.1.x, writing
`links = "Net"` and `reverse = "posts"` on `Post.carries` finds
`Frame.posts` through Net. The engine reads **every table with that
same field**, including Slide. An unrelated field also called `posts`
has a different property number and contributes nothing.

If net N names P once and slide S names P twice, the engine's distinct
list holds `[N, S]` and `incoming` holds `[N, S, S]` with Net first in the
layout. Use `links = "Frame"` so the generated type accepts both. With
`links = "Net"`, the plain accessor can give `missing_thing` for S and
a compiled `incoming` call can stop on the kind check.

Both reads need coverage for Net **and** Slide. Even with worldwide Net
coverage and an empty local Slide table, an unseen slide could name P.
Without enough coverage for `frame.posts` the result is `outside_coverage`
about `slide`, even for a count.

### Which row came first?

`incoming` scans concrete source tables by increasing kind number in
the layout. Within a table it follows live rows, then the forward list
from left to right. For an inherited link this groups sources by table.
There is no common insertion order across tables. A forward reference
can allocate an ID before its row arrives. That makes no difference here.

- JSON arrays and example drawings keep their order within each table.
  Replacing a live row in the same table keeps its place. New rows and
  rows added back after removal go at the end. A wrong target kind
  hides a stored row until the engine can check its links again. That
  row keeps its place. A row rejected before storage, for example for
  an invalid choice, gets its place when accepted.
- [Tables](tables.md) use the sequence supplied to the loader, across
  batches and Arrow chunks. For GeoParquet this is the reader's output.
  Changing the order of row groups or files can change the first link.
  The engine cannot recover a writer's order after a sort or parallel scan.
- [Checked pieces](../contract.md#checked-pieces) restore relative order
  from the snapshot being cut. Recut after edits and when updating workers.
  Independent extracts lack that shared ordering evidence.
- A [kept run](keep.md) saves live rows in order. Replaying it away from
  the original data rebuilds both lists. A detached report alone has
  no map to traverse. Sorting findings by key cannot recover row order.

If a business rule needs the same priority across reordered exports,
store that priority explicitly and settle ties. For **both** reverse reads,
a missing source table, an unknown forward field or insufficient survey
coverage can leave a gap even for a count. See [coverage](../contract.md#map-coverage).

## A map

[Data in, verdicts out](in-and-out.md) follows a park survey through a nightly Python run, an inspection lookup and a comparison with the last run. See [which fixes can be proved](results.md#when-a-finding-disappears).

In Python, [open a map from coordinates, Shapely or Arrow](tables.md) with one table per kind. The same page shows how to save findings and gaps as GeoParquet.

All hosts take JSON rows of each kind, with the names and the units that you have.
For field suggestions in an editor or a first check of a file, generate
[JSON Schema](json-schema.md) with `lox json-schema FOLDER`.

```json
{
  "crs": "OGC:CRS84",
  "units": { "swing": { "height": "m" } },
  "swing": [
    { "id": "A", "geometry": [[20000000000, 10000000000], [20000022211, 10000000000]], "height": 2.5 },
    { "id": "B", "geometry": [[20000000000, 10000060000], [20000022211, 10000060000]], "height": null }
  ]
}
```

- Each position is longitude then latitude in integer billionths of a degree. At a pole longitude is zero.
  Use `position(lon_deg, lat_deg, m(3), m(4))` for a point 3 m east and 4 m north of a park landmark.
  Include `"crs":"OGC:CRS84"` on every map and edit.
- Whole numbers can have a decimal point in rows, examples, table columns, settings and profiles. A surveyed height of `2000.0` means `2000`. For `2000.5` mm, use `2000500` with a survey declared in `um` or round before import. Keep whole counts strictly between −2^53 and 2^53. [Input limits and ids](../contract.md#whole-numbers-on-input)
- If a decimal half step matters for a quantity, round it before writing the map and give a whole number in the smallest unit. The engine scales in binary floating point. It reads `500.5 um` as 501 µm but `0.5005 mm` as 500 µm.
- `null` says that there is none, if the schema allows it. What a row leaves out, nobody knows.
- **`"swing": []` says that there is no swing in the area supplied.** Without it nobody knows, and a rule that asks which swings lead to something has no verdict. If several kinds have that link, say it for each of them. Missing tables also leave gaps in searches. A missing outgoing list can make a reverse count uncertain anywhere on the map.
- An id is there once on the whole map, not once for each kind. It has 1 to 64 letters, digits or signs, and no spaces.
- A link is an id or a list of ids. An id missing from a globally complete set of destinations gives a schema finding on the source property. A read that needs the absent or rejected target gives a gap. A wrong-kind target rejects the source row. To check just one id in a known list, use `frame.links_to(Frame.posts, post)`. If `frame.knows(Frame.posts)` is true, `frame.written(Frame.posts)` counts every entry even when an end is absent. A supplied `[]` counts as zero. Both rows claiming the same id are rejected.
- An area closes from its last position to its first. Its size and what it holds follow the even-odd rule. Each crossing of the outline changes inside to outside or back again, in either direction. The border belongs to the area.
- **Keep each drawing within 20 km of its first position.** Something longer comes in pieces, each with a link to the whole and with how far along it begins. The distance is rounded by less than 0.1 µm, differently at each longitude, so a drawing that ends within that of the limit can fit at one and be refused at another.
- An edit replaces rows by id. `"removed": ["A"]` takes A away. An empty list marks the table as supplied and keeps its rows. In an edit, `"swing": null` withdraws the whole table. Omitting it leaves it unchanged. Each anonymous occurrence stays separate until a new id matches its usable drawing and other fields, you withdraw its table or you open a fresh map. See [anonymous edits](wiki/Missing-values.md#anonymous-edits).

`lox layout .` (or `lox-schema layout` in the checkout) prints the schema as JSON, for programs. The engine opens a map with that text and takes rows as above, so whoever has the engine needs no Python: see [`page/core.mjs`](../page/core.mjs).

## What the engine measures

Use `post.place().distance_to(frame)` for a clearance and `a.distance_to(b)` for two whole drawings. TypeScript spells it `distanceTo`. In Rust add `?` when either argument is a drawing. A point inside an area is at distance zero. For clearance to the edge use `border_distance(area, place)` from `kinds`. For a pin use `nearest_pin(frame, place)` from `kinds` (`nearestPin` in TypeScript). It favours the [first edge within about a third of a millimetre of the minimum](nearest.md). An edge within that cutoff always counts, and rounding can admit one just beyond it. All languages agree on the native host and the page. Measuring to that pin can change a verdict.

A Python rule can join places from different drawings with
`line_through([a, b])` from `loxodrome.rules`. Use the line in this
judgement, including for a pin between the drawings. A missing height
stays unknown and a gap identifies the source drawing. See the
[walk outline and middle](python/write.md#join-places).
TypeScript has `lineThrough` and Rust has `loxodrome_rules::line_through`.

The files `kinds.py`, `kinds.ts` and `kinds.rs` have functions for every schema: `place_along` and `length_before` along a line, `direction_deg`, `line_direction_deg`, `vertex_turn_deg` and `turn_deg`, `left_of`, `border_distance`, `border_nearest`, `nearest_pin`, `crossings` and `own_crossings`. [`schema/src/engine.toml`](../schema/src/engine.toml) says what each gives. In Python:

```python
for place in crossings(chute, pit):  # where the chute comes over the border of the pit
    after = place_along(chute, length_before(chute, place) + m(1))
```

`near(kind, to, within)` comes from `loxodrome.rules` itself. It finds everything of a kind that is so near to a place or a thing, the nearest first. The rule says how far it looks, and is stopped if it looks farther: whoever judges only a part of a map needs that much around it.

```python
@rule("post.clear", version=5, limit=AtLeast("min_room_mm", Length), reach=m(2), horizon=m(2))
def post_clear(post: Post) -> Measured:
    """A post stands apart from other posts and from what it does not carry."""
    place = post.place()
    # The post itself is there too.
    if len(near(Post, place, mm(300))) > 1:
        return Measured(mm(0)).at(place)
    # On a tie, near visits frames in id order. The first free frame gets the pin.
    for frame in near(Frame, post, m(2)):
        if frame.links_to(Frame.posts, post):
            continue
        frame.name_in_finding()
        return Measured(post.distance_to(frame)).at(nearest_pin(frame, place))
    return Measured.nothing()
```

An example is judged at several places on Earth and turned there. For a rule that compares with north, add `north_up=True` to it, `.north_up()` in Rust and `northUp(example(…))` in TypeScript.

## Turns at corners

Add a table heading `[quantity.Angle]` on its own in `schema.toml`. This
supplies `units = { mdeg = 1, deg = 1000 }`. Keep that line if you already
have it. Rebuild after adding a quantity. The generated `kinds` now
includes `Angle`, `turns` and `angle_between`. An existing nonstandard
scale or a custom measurement shadowing either helper, `vertex_turn_deg`
or `turn_deg`, keeps its own meaning and disables the pair of helpers.

For a maximum in either direction, take the **absolute value before
choosing the largest**. Here is a Python version of the park rule for
a line called Chute. With the settings on `@rule`, leave out the
`.toml` file beside the rule.

```python
from loxodrome.rules import AtMost, Measured, rule

from tests.park.kinds import Angle, Chute, turns


@rule(
    "chute.bend",
    version=1,
    severity="warning",
    limit=AtMost("max_bend_deg", Angle, exact=True, value=90, range=(0, 180), why="Leave a rider room to turn"),
)
def chute_bend(chute: Chute) -> Measured:
    """How sharply does the chute turn at its sharpest corner?"""
    worst = Angle(0, "deg")
    at = chute.start()
    for corner, turn in turns(chute):
        if abs(turn) > worst:
            worst, at = abs(turn), corner
    return Measured(worst).at(at)
```

The rule uses [exact comparison](numbers.md#full-readings) at 90°.
A straight line measures zero. The first largest bend gets the pin.
The park shares [one settings file](../tests/park/rules/chute_bend.toml)
across [Python](../tests/park/rules/chute_bend.py),
[TypeScript](../tests/park/rules/chute_bend.ts) and
[Rust](../tests/park/rules/chute_bend.rs).

**Leave room at 90° if the rule allows it.** A drawn right angle can
measure 90.004308°. Even a right angle on the grid can give
90.00000000000006°. Both fail an exact limit of 90°. For
[grid error alone](#how-short-is-too-short), allow 0.019° when both
legs are at least 1 m, or 0.002° when both are at least 10 m.
If the limit must stay at 90°, give a gap when the uncertainty could
change the verdict. Example tolerances apply only to examples.

For legs of at least 1 m, put this expression after `limit=` on `@rule`
to allow 19 millidegrees. For legs of at least 10 m, use `value=90002`.

```python
AtMost("max_bend_mdeg", Angle, exact=True, value=90019, range=(0, 180000), why="Leave a rider room to turn")
```

**Bearings** run clockwise from local north in [0°, 360°). For A–B–C,
`turns` looks from B towards both neighbours in B's plane, then reverses
the first ray to follow the walk. The signed change lies in (−180°, 180°].
Right is positive, left negative, straight zero. Either exact half turn
gives +180°. The same convention holds for `turn_deg(before, after)`,
which returns a number. From 359° to 1° gives +2°, the reverse −2°.
To detect a swing keep the signs in order. Choose a minimum meaningful
change before counting sign changes near zero or a reversal.

Each pair is a place and an Angle. Visit interior vertices in drawing
order, including straight continuations. Consecutive positions with
the same longitude and latitude in nanodegrees count once, at the first
copy. Heights play no part. A–B–B–C still has the bend at B. A–B–A has
one reversal. Endpoints never form an extra corner. A single resolved
leg gives an empty list.

If two distinct positions project to the same micrometre, skipping that
leg could hide a reversal. In that case `turns` gives a `too_short` gap
for the line, even if other corners have bearings. The same applies
if the whole line has no direction or a leg exceeds the 20 km chord
limit. An invalid drawing can give a schema gap earlier.

**Two kerbs meeting at B.** Take `a = direction_deg(B, A)` and
`b = direction_deg(B, C)` pointing out from the junction. If either
is `None`, raise `NoVerdict("too_short", kerb)`. Otherwise
`angle_between(a, b)` gives the smaller unsigned opening in [0°, 180°].
A straight continuation has a 180° opening and zero turn. At a bend
`line_direction_deg` gives the outgoing bearing, so it cannot supply
both rays. These are local plan directions. The distance library's
initial and final geodesic bearings answer a different question.

| Python | TypeScript | Rust |
| --- | --- | --- |
| `turns(line)` | `turns(line)` | `turns(line)?` |
| `angle_between(a, b)` | `angleBetween(a, b)` | `angle_between(a, b)?` |
| `Angle(5, "mdeg")` | `new Angle(5, "mdeg")` | `Angle::new(5., "mdeg")` |

### How short is too short?

Estimate the grid effect in a fixed plane. On a square grid of pitch
*g*, rounding both endpoints can move the difference vector by up to
*g* on each axis. For a leg of length *L* the heading error is at most
asin(√2 *g* / *L*) when the ratio is below one. Add the two bounds at a
corner, even though the legs share an endpoint. Measure error around
the circle, since a tiny movement can exchange +179.99° and −179.99°.

| Leg length | One heading, 0.1 mm pitch | Turn, two equal legs | Turn allowing 0.113 mm pitch |
| --- | ---: | ---: | ---: |
| 10 cm | 0.0811° | 0.1621° | 0.1832° |
| 1 m | 0.00811° | 0.01621° | 0.01832° |
| 10 m | 0.000811° | 0.001621° | 0.001832° |

Values round up. The last column allows 0.112 mm per nanodegree
plus 0.001 mm for projection rounding. This estimates coordinate
quantisation alone. It excludes survey error, changes of plane and
geodesic distortion. A grid-sized leg can lose its heading altogether.

For a 0.02° turn error budget from the grid alone, require both legs
to be at least 1 m. Put that choice in settings. If a shorter nonzero
leg could change the verdict, give a gap. Dropping it could erase the
sharpest corner. Use longer chords only if the rule calls for a turn
over that distance. An example tolerance never relaxes the limit.

## A value all along a line

What share of the first 12 m of a stream is narrower than 850 mm?
Take what fits and leave a meter off each end.

```python
from loxodrome.rules import m, mm, nearest_gap

water = nearest_gap(stream.left, stream.right).up_to(m(12)).trim(m(1))
share = water.share_below(mm(850))
```

Walk the left bank. `nearest_gap` finds the closest place anywhere on the right, even around a bend. Trimming shortens only the walk. `paired_gap` pairs equal fractions of the original lengths, turning the second bank to match ends. [A detour can change a verdict](../bench/along/design.md). Each bank can be one line or several joined in order, drawn either way.

`water.min()` gives the pinch distance (`.value`) and places (`.at`, `.beside`). Extrema can lie between drawn places. The share and `water.mean()` count length. `share * water.length()` totals all narrow patches.

Use `.first(m(12))` to require all 12 m. Missing or empty stretches give `too_short`. Distances start at the trimmed end, so `water.at(m(2)).after` is 3 m from the original start.

`water.readings()` visits ends, breaks (including switches of nearest place) and interior minima. Gaps can curve between readings. Ask there with `.at(…)`. Remeasuring displayed places can differ from the local plane on long edges.

The same questions work on signed `height_above(a, b)` and on `heights(a)`. For heights, `.rate_at(…)` gives slope and `.max_rate()` the steepest absolute slope.

See how to show the pinch in [Python](../tests/park/rules/post_passage.py), [TypeScript](../tests/park/rules/post_passage.ts) and [Rust](../tests/park/rules/post_passage.rs). [How the engine measures](wiki/Engine.md#values-along-a-line) covers corners, errors and cost.

### How often does a stream widen and narrow?

For both stream rules, start a separate park with the [stream schema](../bench/along/schema.toml)
as `park/schema.toml`. Save this rule as `park/rules/stream_swings.py`.

Widths of 800, 920, 890, 1050 and 850 mm give two swings at 100 mm.
The stream widens by 250 mm, then narrows by 200 mm. The 30 mm dip
does not split the climb. Count both swings and pin the largest by
absolute change, keeping the first on a tie.

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, mm, nearest_gap, rule
from park.kinds import Bank, Stream


@rule("stream.swings", version=1, severity="warning", limit=AtMost("max_swings", value=0, why="Review each change"))
def stream_swings(stream: Stream) -> Measured:
    """Count changes of at least 100 mm and show the largest."""
    width = nearest_gap(stream.left, stream.right)
    swings = width.swings(at_least=mm(100))
    if not swings:
        return Measured(0)
    biggest = swings[0]
    for swing in swings:
        if abs(swing.change) > abs(biggest.change):
            biggest = swing
    return Measured(len(swings)).at(biggest.start.at).show(to=biggest.end.at)


banks = [
    draw(Bank, "L", geometry=[(0, 0, 0), (20.5, 0, 0)]),
    draw(Bank, "R", geometry=[(0, 0.3502, 0), (10, 0.35, 0), (20, 0.35, 0), (20.5, 0.1, 0)]),
    draw(Stream, "S", left=["L"], right=["R"]),
]
EXAMPLES = [Example("Long level approach", banks, fails("S", 1, at=(0, 0), to=(20.5, 0)))]
```

A steady taper can give one swing. No qualifying change gives an empty list. A swing ends at its extreme once the
value comes back by **at least** the limit. Keep the final qualifying move
too. Smaller moves at either end drop out. Give a positive finite length.
The readings include every turning point, but a change that matches
the limit to the last digit can fall on either side because of
ordinary floating-point rounding far below a micrometer.

**Never use `swing.length` to decide whether a change is sudden.**
It can include the nearly level part before the change. A stream stays
level for 20 m, then narrows by 250 mm in half a meter. Just 0.2 mm of
noise can put the widest point at the start, making the swing over 20 m
long. Map positions are about 0.1 mm apart on the grid and drawing noise
can be larger. Only exact ties give the shortest swing, leaving the last
tied start and reaching the first tied end. Even 1 µm can break a tie.

### How much can a stream narrow within 1 m?

Save as `park/rules/stream_within.py`. Walk the left bank in 50 mm steps.
For each step, take the greatest width on that step and the least width
from its start to one meter beyond its end. Pin the peak and show the low.

```python
from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, m, mm, nearest_gap, rule
from park.kinds import Bank, Stream


@rule(
    "stream.within",
    version=1,
    severity="warning",
    limit=AtMost("max_drop_mm", Length, value=200, exact=True, why="A pinch"),
)
def stream_within(stream: Stream) -> Measured:
    """Check every narrowing within a meter, allowing for the step size."""
    width = nearest_gap(stream.left, stream.right)
    end, step = width.length(), mm(50)
    start, worst = mm(0), mm(0)
    top = width.at(start)
    bottom = top
    while start < end:
        stop = min(start + step, end)
        peak = width.between(start, stop).max()
        low = width.between(start, min(stop + m(1), end)).min()
        drop = peak.value - low.value
        if drop > worst:
            worst, top, bottom = drop, peak, low
        start = stop
    return Measured(worst).at(top.at).show(to=bottom.at)


banks = [
    draw(Bank, "L", geometry=[(0, 0, 0), (0.5, 0, 0)]),
    draw(Bank, "R", geometry=[(0, 0.35, 0), (0.5, 0.35, 0), (0.5, 0.1, 0)]),
    draw(Stream, "S", left=["L"], right=["R"]),
]
EXAMPLES = [Example("Pinch at the end", banks, fails("S", mm(250), at=(0, 0), to=(0.5, 0)).within(mm(0.2)))]
```

**A pass covers every drop within a meter up to floating-point rounding.**
For any start in the step,
the peak is at least as wide and the longer stretch contains the whole
next meter that fits. Its low is at most the width at any possible end
of the drop, even on a curve. Both stretches stop at the bank's end. This also
works for a cut last step or a stream shorter than 50 mm.

The rule can also count a drop over as much as 1.05 m or a rise within
one 50 mm step. Use a smaller step for a tighter check.

On [500 random streams](../tests/test_window_recipes.py), we also tried
starts every 5 mm and took the minimum over the next meter or to the
end of the stream, whichever came first. The step rule gave up to
**46.64 mm more**. In two cases it gave less by under a trillionth
of a millimeter from floating-point rounding.

On a straight 200 m stream with 400 places evenly spaced on each bank,
1 m apart across the water, the compiled rule took **204,000,000 steps**
on the native host. The rule gets 5,000,000,000 per map plus 100,000,000 per
stream. For many long streams, allow more in [`budgets.toml`](many-rules.md#rules)
or try 125 mm steps if a check reaching 1.125 m suits the rule. That took
82,000,000 steps on the same stream.

For taper use `width.max_rate()` for the greatest absolute rate and
`width.rate_at(m(2))` for the signed rate at 2 m. A short noisy edge
can dominate the maximum.

### Is one survey height wrong?

Check a chute for a spike even if it goes downhill all the way.
At every possible centre, compare its height with the straight line
between two heights the same distance `a` away along the chute.

```text
       left ----- a ----- centre ----- a ----- right
       at                 beside
```

Take the change twice. The second change is
`left + right - 2 × centre`. A **bump** gives a negative value,
a **hollow** a positive one. Compare the magnitudes of `min()` and
`max()`, halve the larger and pin its `beside`. An even slope gives zero.

| Park rule | With 200 mm on each side |
| --- | --- |
| [Python](../tests/park/rules/chute_spike.py) | `heights(chute).change_over(mm(200)).change_over(mm(200))` |
| [TypeScript](../tests/park/rules/chute_spike.ts) | `heights(chute).changeOver(mm(200)).changeOver(mm(200))` |
| [Rust](../tests/park/rules/chute_spike.rs) | `heights(chute)?.change_over(mm(200.))?.change_over(mm(200.))?` |

**Make `a` at least as long as each edge beside the suspect height.**
Otherwise an interpolated neighbour shares some of the error and the
spike looks smaller. Too far and a real bend looks like a spike. A change of slope
from 10% to 20% gives `a × 0.10 / 2`, or 10 mm at 200 mm and 25 mm at
500 mm. The [park warning](../tests/park/rules/chute_spike.toml) asks
to recheck the survey when the deviation rounds to more than 15 mm.
A single 20 mm error on an even slope can trigger it, as can a real step.

**At the ends** the first and last `a` have no centres to check.
Try a shorter `a` on end stretches cut with `first` or `between`.
Check the endpoints themselves against a fresh survey.
Two windows must fit (`too_short`, allowing 1 µm per change).
A missing height needed for any of the three readings gives `missing_height`.

Use `swings` to count rises and falls of a given size, `max_rate` for
the steepest absolute slope, and this check for a local survey outlier.

### How far does a chute fall over exactly 5 m?

**Over** compares ends exactly 5 m apart, while **within** counts any shorter drop too.
Use a sliding window on `heights`, `height_above` or a change of either.
Give a positive finite length. A width such as `paired_gap` cannot take a change.

The park rule in [Python](../tests/park/rules/chute_over.py),
[TypeScript](../tests/park/rules/chute_over.ts) and
[Rust](../tests/park/rules/chute_over.rs) shares [one limit](../tests/park/rules/chute_over.toml).
The line is level for 3 m, falls 800 mm over 4 m, then stays level.
The first window with the full fall starts at 2 m and ends at 7 m.
Starting only at drawn places misses that first window.

For the survey at the top of this page, save as `park/rules/chute_over.py`.

```python
from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, heights, m, mm, rule
from park.kinds import Chute


@rule("chute.over", version=1, severity="error", limit=AtMost("max_fall_mm", Length, value=300, why="One step"))
def chute_over(chute: Chute) -> Measured:
    """Limit the fall over exactly five meters."""
    fall = heights(chute).change_over(m(5)).min()
    return Measured(max(mm(0) - fall.value, mm(0))).at(fall.at).show(to=fall.beside)


EXAMPLES = [
    Example(
        "First window ending at the foot",
        [draw(Chute, "C", run=[(0, 0, 800), (3, 0, 800), (7, 0, 0), (10, 0, 0)])],
        fails("C", mm(800), at=(2, 0), to=(7, 0)),
    ),
]
```

`change_over` (`changeOver` in TypeScript) gives a profile of **end height
minus start height**. Here the minimum is −800 mm. Reverse the sign and
clamp at zero so an uphill chute has no fall. For the average slope use
`slope(fall.value, w)` with the effective length `w`. Here it is −16 %.
A short ledge can disappear in the average.

- `at` and `beside` mark the start and end on the first side. `after` counts
  from its original start. Exact ties give the first start.
- A 12 m line has 7 m of starts. Slice before the change to keep whole
  windows inside the slice, or afterwards to select their starts.
- Only the heights needed for the ends count. An unknown height needed
  to interpolate an end gives `missing_height`. A minimum needs every window.
- A window as long as the stretch gives one reading. A request up to 1 µm
  longer uses the stretch length. Any more gives `too_short`.

Draw 5 m east at 51° north and the grid gives **4,999.97 mm**.
Then `line.change_over(m(5))` gives `too_short`. Use
`line.change_over(min(m(5), line.length()))` only to judge a shorter chute in full.

### How far does it fall within 5 m?

A chute falls 400 mm and climbs back 200 mm in its first 2 m, then stays
level. Over exactly 5 m it falls at most 200 mm. Within 5 m the answer
is 400 mm. Try each bend at either end of the window and take the lowest
place inside it. This loop needs a complete survey.

Save as `park/rules/chute_within.py`.

```python
from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, heights, m, mm, rule
from park.kinds import Chute


@rule("chute.within", version=1, severity="error", limit=AtMost("max_fall_mm", Length, value=300, why="One step"))
def chute_within(chute: Chute) -> Measured:
    """Limit the fall within five meters."""
    line = heights(chute)
    w = m(5)
    worst, top = mm(0), mm(0)
    for bend in line.readings():
        for start in (bend.after, bend.after - w):
            if mm(0) <= start < line.length():
                low = line.between(start, min(start + w, line.length())).min()
                fall = line.at(start).value - low.value
                if fall > worst:
                    worst, top = fall, start
    return Measured(worst).at(line.at(top).at)


EXAMPLES = [
    Example("Level", [draw(Chute, "C", run=[(0, 0, 200), (6, 0, 200)])]),
    Example(
        "Climbs back", [draw(Chute, "C", run=[(0, 0, 400), (1, 0, 0), (2, 0, 200)])], fails("C", mm(400), at=(0, 0))
    ),
]
```

## Measurements for all three

In a source checkout, if rules in several languages need the same measurement, write it once, as a module that they call. The schema says what it takes and gives:

```toml
[measure.sand]
about = "How deep the sand is into which a chute leads. None if there is no sand."
takes = { chute = "Chute" }
gives = "Length"
may_be_none = true
```

A crate beside it has the function, here in [`tests/park/measures`](../tests/park/measures/lib.rs). `lox-schema` prints a function `sand(chute)` with the same types for rules, and units that do not fit do not compile:

```rust
kinds::make!(sand);

pub fn sand(chute: Chute) -> Known<Option<Length>> {
  chute.into()?.depth()
}
```

A measurement can also give a line that is not on the map, such as several lines as one: `AnyLine::through(places)`. This 0.1.0 constructor accepts coincident places, keeps pins without routes and attributes missing heights to the judged thing. Use `line_through(places)?` for a checked path with a route and the source of missing samples. With either constructor, a nearby search from the line or any place on it stops the rule.

In the park, `strip_crossings(left, right)` (`stripCrossings` in TypeScript) makes a closed line and asks `own_crossings` about it. A join can cross a side even when the sides never meet. Draw both sides from the same end. An empty list means [one simple area](wiki/Engine.md#does-a-strip-enclose-one-area). [`post.strip`](../tests/park/rules/post_strip.py) takes the two frames in ID order, so renaming them can change which crossing it marks first.

`measures` in the [`Makefile`](../Makefile) builds it into the folder `measures` beside the schema. A rule remembers the edition that it was built with, so after a change build the measurement first and then its rules. A new release of loxodrome is such a change, because it changes the version of the crates the measurement is built from. Rules that call no measurement of yours need nothing, and modules you do not rebuild keep working together. What a value is between the modules, and what "nobody knows" is, stands in [`contract.md`](../contract.md#measurements-in-a-module-of-their-own). A rule in Python takes it from `kinds.py`, `from tests.park.kinds import sand`, and `loxodrome.rules` finds the module in that folder.

A host gets the module beside those of the rules: `lox-judge` as one more file, and a page as `new Measures(core, schema, bytes)`: `new Rule(core, schema, bytes, [measures])`.
