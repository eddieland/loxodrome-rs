# What to measure

- `AtMost` (`<=`) and `AtLeast` (`>=`) pass on equality. `Below` (`<`) and
  `Above` (`>`) fail on equality. The comparison in `check` has to use the
  sign of the type.
- Every limit on a quantity says how it compares. With `round_to=mm(1)`
  the engine rounds the reading to the nearest millimetre, halves away
  from zero. With `exact=True` it compares the full reading. At a maximum
  of 800 mm, 800.3 mm passes the first and fails the second. Exactly 800 mm
  passes both. Name the limit after its unit, `_mm` for `mm(800)`.
- Supply whole base units if a decimal tie matters, for example 900500
  with unit `um` for 900.5 mm. Keep signed differences unless the question
  asks for the magnitude. Then use `abs(difference)`. Test equality with
  a known value. A drawing can shift on the map grid.
- A count takes a bare number and no rounding. For a ban write
  `max_bags: AtMost[int] = limit(0, why="Keep the shelf clear.")`.
  Use plain integers in `fails`.
- Put several limits in the signature and all of them in one call, as in
  `check(start <= max_start_mm, end <= max_end_mm)`. The first one in the
  signature leads the finding.
- A number that is no limit is a `setting(mm(500), why="Leave out short steps.")`.
- A yes or no needs no limit. Return `Pass()` or `Fail("not signed")`, and
  expect `fails("P", "not signed")`. A rule with a limit always returns `check`.
- For a separate file leave `limit(round_to=mm(1))`, `limit(exact=True)`,
  `limit()` for a count or `setting()` in the signature. Move all numbers
  together, severity and exceptions too, into the rule's TOML file.

      severity = "error"
      max_level_mm = 800
      why = "Keep water at or below the sill."

- A forbidden band has only the older form, with `limit=` on `@rule`,
  a result type of `Measured` and `return Measured(reading)`. `Band("low_mm", "high_mm", Length, value=100, why="Space below", upper_value=500, upper_why="Free above this level")`
  fails strictly **inside**. Both ends use the same reading.
  For a count omit `Length`. Test both ends and both inner neighbours.
  For a warning inside the band and an error from the upper edge,
  use two files and ids. Give the error rule `Below("high_mm", Length, value=500, why="Stop here.")`
  in that form, or `high_mm: Below[Length] = limit(mm(500), round_to=mm(1), why="Stop here.")`.
  At the upper edge the warning check passes and the error fires. Check both
  keys on every row, including two gaps for an unknown reading.
- A missing field means unknown. Read it directly to let the engine give
  a gap. Use `Skip("no lid")` with a reason only where the rule does not
  apply, and `return Gap("cannot_measure", bin)` where the evidence is missing.
  In an optional choice or link a known none is `None` in Python,
  `null` on the map and `false` in a selector. Check `limits_by`.
  If a field is absent from the schema, propose it with meaning and units.
  Check the proposal before replacing the schema. Rebuild all modules after a change.

  ```sh
  lox schema-change . proposed.toml
  ```

## Corners

Add `[quantity.Angle]` to the schema. Import `Angle`, `turns` and
`angle_between` from `kinds`. On `@rule`, set `severity="warning"`. Take
`max_bend_deg: AtMost[Angle] = limit(Angle(89, "deg"), round_to=Angle(1, "deg"), why="Leave room to turn")`.
Start with `worst = Angle(0, "deg")`. In `for _, turn in turns(line):`
take `worst = max(worst, abs(turn))`. End with
`return check(worst <= max_bend_deg)`. Right is positive, left negative,
a reversal +180°. Repeated points count once. A distinct leg without
a bearing gives a gap.
For two outgoing bearings use `angle_between(a, b)`. Expect
`Angle(2, "deg")` for 359° and 1°. A very short leg can reverse the
sign. Give a gap if the grid leaves the verdict open. For a right
angle, an exact limit of 90° leaves no room for grid error. If the
rule allows it, budget 19 mdeg when both legs are at least 1 m or
2 mdeg when both are at least 10 m.

## Exceptions

List selector fields in `limits_by` at the top of the schema. A field
can declare `choice = ["open", "covered"]` alongside its `about`.
For alternatives use a single exception such as
`exceptions=[When(any_of=[{"staffed": True}, {"fenced": True}], limits={"max_height_mm": mm(800)})]`.
Either flag suffices. A single `where` table requires every entry.
Use `off=True` in `When` to exempt a judged end. When testing
possible settings for an unknown flag, off counts like a pass.
Return early with a `Skip` only when the **whole job**
is out of scope. Test both a missing selector and a missing measurement.

With `each`, the engine checks both ends of the link. For a park book
exchange, put `exceptions=[When({"staffed": True}, off=True)]`
in the settings and list `staffed` in `limits_by`. Even for a staffed
shelf, use `return check(other.height <= max_height_mm)`. With a 100 mm
maximum, an active book measuring 101 mm still gives a finding on `S/B`.
Returning early for the shelf would skip the book too.

## Links and searches

When a walk without a kerb is a broken record, give `[kind.Walk.kerb]`
an `about`, `links = "Kerb"` and `required = true`. Use `walk.kerb[0].start()`.
Draw both ends. For `draw(Walk, "W", kerb=[])` or an omitted list expect
`no_verdict("W", "schema")`. A written id may still be outside the survey.

Declare `links = "Book"` and `about` under `[kind.Shelf.books]`.
Supply ids in order, for example `books=["B", "X", "B"]` in a drawing.
`shelf.written(Shelf.books)` counts entries, including repeats and
absent targets. `len(shelf.books)` needs the targets. Supply `[]` for none.
A reverse list gives each source once in ascending map ID byte order.
If Z names B twice and A once, B sees A then Z, even if Z came first.
For every entry import `incoming` from `loxodrome.rules`. With
`Book.shelves` reversing `Shelf.books`, `incoming(book, Book.shelves)`
gives Z, Z, A in that case. It follows concrete kind number, then
supplied row order, then list position. A source with an omitted list
can give `unknown_incoming`. Supply all tables on maps. Examples treat
unmentioned tables as empty.

Use `each=Shelf.books` and arguments `shelf: Shelf, other: Book`
to judge each link. If S omits the list, an active shelf gives
`missing_link`. An exempt shelf gives no answer for the omitted list.

On a **complete map** with `staffed=False` on S, B present and X missing,
expect two answers for `S/B` and `no_verdict("S/X", "schema")`.
Give each expected failure or gap as another argument to `Example`.
In the report check the gap's `cause` against `schema.missing_target/S@books`.
If S is exempt, the schema still reports X missing, with no gap for `S/X`.

When a survey window limits the book table, X may lie outside it.
There is no schema finding for X. An active S gives `outside_coverage`
on `S/X`. With S exempt, X leaves no trace. Both checks of B still run.

Following the list yourself needs all the targets. Use `each` to
keep the other answers when one target is missing.

For independent neighbours use `emit(other, lambda: check(other.height <= max_height_mm))`
inside the loop. Put uncertain reads inside the callback to keep a gap local.
Finish emissions with `return Done()`. An unanswered read
outside cancels pending answers. Keys in examples use `S/B` for a link,
`S@B` for an emission. Repeated emissions to one partner need distinct
positions along the first drawing as a third argument.

For one answer about each two neighbours use `each=pairs(Walk, within=m(2))`
with `walk: Walk, other: Walk` and return a `check` on `distance(walk, other)`.
The engine finds each pair once, the smaller id first, and `within`
replaces `reach`. A gap on one pair takes all answers of its first walk.

Links miss unrecorded neighbours. Use `near(Kind, thing, radius)` with
a declared `reach` covering the largest allowed search. A thing skips
itself. A place can find its own thing. Ties come in id order.
The search includes equality on the actual map. Converting a drawing
to nanodegrees can move a point just outside the radius before any
limit rounds its reading. Check both sides of the search edge, a tie
and a survey edge. See [the nearest boardwalk](nearest.md).
Direct distance to a known drawing needs no search. With two point
kinds call `a.distance_to(b)` on the two rows. The point field itself
has `place()`. Inside an area the distance is zero.
Use `border_distance` for the outline.

Import helpers from `loxodrome.rules` and generated geometry functions
from `kinds`. For a fixed lookup write `WIDTHS = {"shed": mm(900), "mower": mm(700)}`
in the file or in `words.py`. Use `WIDTHS.get(name)` and check for `None`
if the name may be missing. Write each entry once and leave the table
unchanged. Keep limits in the signature or TOML.
To count or group, fill a dict in the function. This gives the lawn that one
mower cuts most often, with things as keys.

```python
times: dict[Lawn, int] = {}
for trip in mower.trips:
    for lawn in trip.lawns:
        times[lawn] = times.get(lawn, 0) + 1
most = max(times.values(), default=0)
```

For lists use `by_day.setdefault(trip.day, []).append(trip)`. See
<https://github.com/eddieland/loxodrome-rs/blob/main/docs/python/subset.md#dicts-that-a-rule-fills>.
For a numeric sort key
use `in_order(walks, key=lambda w: w.pace)` from `loxodrome.rules`.
Ties follow id order.
For a list of links in a helper use `Links[Book]`.
