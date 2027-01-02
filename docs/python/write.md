# Write a rule

Decide what to measure before choosing the limit. A rule checks one
kind of thing at a time. The schema gives that thing its fields.
The Python function measures it. The decorator sets the limit and explains
why it matters.

If you have rules from 0.1.1, they still work.
[Old and new side by side](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rewrite-0.2.md)
shows how to write them as plain checks.

## Find a measurement

Run `lox find . --words crosses itself` beside `schema.toml`. With a line
or an area, you can find crossings even before any rule uses them.
Import generated functions from `kinds.py`, for example
`from kinds import own_crossings`. A kerb crosses or touches itself if
`len(own_crossings(kerb)) > 0`. A closed line alone does not count.

| What do you want to know? | Which word? |
| --- | --- |
| Where a line or border crosses itself | `own_crossings` |
| Where two lines or borders touch or overlap | `crossings` |
| A line through places in order | `line_through` |
| How far apart two drawings are | `distance_to` |
| Where to pin a finding at equal distances | `nearest_pin` |
| Width along two sides, nearest or paired | `nearest_gap`, `paired_gap` |
| Average slope over a fixed window | [`change_over`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#how-far-does-a-chute-fall-over-exactly-5-m) |
| A spike or wrong survey height | [`change_over` twice](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#is-one-survey-height-wrong) |
| Wiggly width or height | `swings` |
| Which neighbours are closest | `near` |
| Direction at a bend and the change in direction | `line_direction_deg`, `turn_deg` |
| Signed turn at each corner of a line | `turns` |
| Signed turn at one vertex | `vertex_turn_deg` |
| Angle between two directions | `angle_between` |
| Steepest slope along a surveyed line | `heights`, `max_rate` |
| A stretch between two offsets | `between` |
| Does text contain a substring? | `part in text` (`text_contains`) |
| Does text start with a prefix? | `text.startswith(part)` (`text_starts_with`) |
| Does text end with a suffix? | `text.endswith(part)` (`text_ends_with`) |

Call `distance_to` on a drawing or place. Import [`line_through`](#join-places),
`near`, `nearest_gap`, `paired_gap` and `heights` from `loxodrome.rules`. On a profile, try
`heights(line).between(start, end).max_rate()` for the greatest absolute slope.

For a pin on a line or border, import `nearest_pin` from `kinds`.
It chooses the first edge drawn within about a third of a millimetre of the
minimum. An edge within the 0.32 mm cutoff always counts, and rounding can
admit one just beyond it.
All languages agree on the native host and the page.
Keep the measurement separate, as in
`Measured(place.distance_to(line)).at(nearest_pin(line, place))`.
Measuring again to the pin can change the verdict.

For directions, import `bearing` and `deg` from `loxodrome.rules`.
Use `bearing(-1)` for 359° or `bearing(359).turn_to(bearing(1))` for +2°.
Add a turn with `bearing(350) + deg(20)` to face 10°.
For [a chute rule with units](https://github.com/eddieland/loxodrome-rs/blob/main/docs/units.md),
use `slope(fall, run)` and compare it with a `Slope` limit.

For the generated corner helpers, add `[quantity.Angle]` to the schema and import `Angle`,
`turns` and `angle_between` from `kinds`. In `for corner, turn in turns(line):`
right is positive, left negative and a reversal +180°. Compare `abs(turn)`
for a limit on either side. For two bearings in degrees,
`angle_between(359, 1)` gives `Angle(2, "deg")`.

For a single vertex from `line.places()`, `vertex_turn_deg(line, corner)`
gives signed degrees as a number. It needs no Angle table. Endpoints
and later copies of a repeated position give `None`. A distinct leg
that loses its bearing on the grid gives a gap. See
[how much room a right angle needs](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#turns-at-corners).

Write a custom measurement in Rust when the available words fall short and
you need one implementation shared across rule languages.
Building it needs a checkout, as shown in
[Measurements for all three](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#measurements-for-all-three).

(notice-board)=
## Read a notice board

The park’s [notice.slow](https://github.com/eddieland/loxodrome-rs/blob/main/tests/notices/rules/notice_slow.py)
tests `"SLOW" in notice.words` on each notice board. Use
`notice.words.startswith("SLOW")` or `notice.words.endswith("SLOW")`
when the position matters. Try `lox find . --words prefix`.
These tests compare exact UTF-8, so case and the spelling of accents matter.
An empty pattern matches even empty text. Missing text leaves a gap.

Either text over 4096 UTF-8 bytes gives `cannot_measure`.
The limit applies to all compiled code and, in interpreted Python, only
to code in the rule’s own folder, so `lox judge` decides.

## Require a link

If every walk needs a kerb, put `links = "Kerb"` and `required = true`
under `[kind.Walk.kerb]` with its `about`. Then
[walk.pace](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/walk_pace.py)
can return `Measured(walk.pace).at(walk.kerb[0].start())`.
A successful read has a first kerb. A written id alone meets the schema
requirement, even when following it leads outside the survey.
Use `lox find . required:link` to find rules that read required links.

## Choose the comparison

Add `why` to each of these limits to explain the number to a reviewer.

| Allowed answers | Limit |
| --- | --- |
| Three or fewer | `AtMost("max_apples", value=3)` |
| Three or more | `AtLeast("min_apples", value=3)` |
| Fewer than three | `Below("max_apples", value=3)` |
| More than three | `Above("min_apples", value=3)` |

For a count, return `Measured(tree.apples)` as in the
[tree rule](tutorial.md#write-three-files). For a length, choose a unit
in the limit name. The engine [rounds](rounding.md) by default.
Use `AtMost("max_gap_mm", Length, value=300, exact=True)` to compare the full
reading and keep the setting in millimetres.

## Use a partly surveyed map

Pass the thing to `near` or `nearest_gap` even with `required = false`.
A missing plan gives a gap. Use `is_drawn(thing)` from `loxodrome.rules`
to choose another survey. An unlocated neighbour, even
one with a null plan, turns a pass or empty return into a gap. Breaches stand.
A minimum count uses only the neighbours found, so “0, at least 1” can
stand even if an unlocated row might have been nearby.
Use `near_drawn` only for a rule about the drawn subset. Try
`lox find . --words only surveyed neighbours` or `lox find . --words has a drawing`.
See [gaps](gaps.md) for how to read the result.

Here each seat needs a support, but the park can survey its position later.
After [installing the wheel](tutorial.md#install-the-wheel), make a folder
for the example.

```bash
mkdir -p seats/rules
```

`seats/schema.toml`

```toml
name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Post]
about = "A support."

[kind.Seat]
about = "A seat."

[kind.Seat.posts]
links = "Post"
required = true
about = "Its supports."

[kind.Seat.geometry]
holds = "point"
required = false
about = "Its position when surveyed."
```

`seats/rules/seat_room.py`

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, m, near, no_verdict, rule

from seats.kinds import Post, Seat


@rule(
    "seat.room",
    version=1,
    severity="warning",
    reach=m(1),
    limit=AtMost("max_nearby", value=0, why="Keep seats more than a metre apart."),
)
def seat_room(seat: Seat) -> Measured:
    """Count other seats within a metre."""
    return Measured(len(near(Seat, seat, m(1))))


P = draw(Post, "P")
A = draw(Seat, "A", [(0, 0)], posts=["P"])
B = draw(Seat, "B", [(0, 0)], posts=["P"])
EXAMPLES = [
    Example("Alone", [P, A]),
    Example("Together", [P, A, B], fails("A", 1, at=(0, 0)), fails("B", 1, at=(0, 0))),
    Example("Missing both", [P, A, draw(Seat, "B")], no_verdict("A", "missing_value"), no_verdict("B", "schema")),
]
```

```bash
uv run lox check seats
```

In the last example B has no list of supports, so its gap cites
`schema.required_link/B@posts`. A's search also needs to know where B is.
Its gap says `missing_value` about B. Supplying the link alone still
leaves B unlocated.

## Give a landing a depth

Here a landing needs at least 300 mm of sand. A rubber mat needs no sand.
Follow the [installation steps](tutorial.md#install-the-wheel) in a new
folder named `landing`. Save each block under the name above it.
The two rules share a schema. A `Pit` marks the centre of the landing.
A `Chute` runs from the top of the slide to its exit and links to the
landing through `into`.

`schema.toml`

```{literalinclude} ../../example/nightly/schema.toml
:language: toml
:end-before: [kind.Search]
```

## Measure the sand

Put one decorated function in a file under `rules/`. Give it a unique
id. Its first parameter names the generated kind. Here an explicit
`None` means a mat. Return `Measured.nothing()` to skip the comparison.
An omitted depth is unknown. Reading it gives a [gap](gaps.md).

`rules/pit_depth.py`

```{include} ../in-and-out.md
:start-after: "A lowercase list gave our second park **zero examples**."
:end-before: "Run this beside your schema."
```

The build compiles this function and its helpers. See
[which Python compiles](subset.md) before writing a longer one.

## Set the limit

Give the number once on the limit with a reason in `why`. Its name tells the engine the unit
and lets profiles override it. Set `severity` on `@rule`. Add `trial=True`
to collect evidence while you review a new rule. Write literal settings,
including inside ranges and exceptions. A `Length` limit ending in `_mm` can take
`value=mm(300)` or `value=300`.
Loxodrome does not support code in another file that rebinds `mm` or
other names the rule imports from `loxodrome.rules`.
Use a [separate settings file](https://github.com/eddieland/loxodrome-rs/blob/main/docs/settings-decorator.md)
for shared schema numbers, rules in several languages or independent review.

## Join places

The chute should end within 500 mm of the centre of the landing.
Join those two places with `line_through` and put the pin halfway
along the line with `place_along`. If the exit is already at the centre,
return a zero offset there. Joining two identical places would give
a `too_short` gap.

`rules/chute_offset.py`

```python
from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Length,
    Measured,
    NoVerdict,
    draw,
    fails,
    line_through,
    mm,
    no_verdict,
    rule,
)

from kinds import Chute, Pit, place_along


@rule(
    "chute.offset",
    version=1,
    severity="warning",
    limit=AtMost("max_offset_mm", Length, value=mm(500), why="Keep the exit near the centre of the landing."),
)
def chute_offset(chute: Chute) -> Measured:
    """How far from the centre of the landing is the exit?"""
    end = chute.end()
    centre = chute.into.place()
    if end.distance_to(centre) == mm(0):
        return Measured(mm(0)).at(end)
    join = line_through([end, centre])
    offset = join.length()
    pin = place_along(join, offset * 0.5)
    if pin is None:
        raise NoVerdict("too_short", join)
    return Measured(offset).at(pin)


def _ride(x: float) -> list[Drawn]:
    return [
        draw(Chute, "C", [(-2, 0), (0, 0)], into="P"),
        draw(Pit, "P", [(x, 0)]),
    ]


EXAMPLES = [
    Example("Centred", _ride(0)),
    Example("At the limit", _ride(0.5)),
    Example("One millimetre over", _ride(0.501), fails("C", mm(501), at=(0.2505, 0))),
    Example("No landing given", [draw(Chute, "C", [(-2, 0), (0, 0)])], no_verdict("C", "missing_link")),
]
```

Check both rules from the folder with `schema.toml`.

```bash
uv run lox check .
```

Expect two examples for `pit.depth` and four for `chute.offset`.
The sand passes at 300 mm and fails at 299 mm. The chute passes at
500 mm. At 501 mm the pin falls halfway from `(0, 0)` to `(0.501, 0)`,
at `(0.2505, 0)` in metres. The finding still names chute `C`.
The last example checks for a `missing_link` gap.

Give `line_through` at least two places from this judgement, in order.
Use `chute.end()` for a place. `chute.geometry.end()` gives a drawing
vertex. Repeats are kept. A line that shrinks to one point on the plan
grid or has a place over 20 km from the first gives `too_short`.
Nearby searches from a constructed line or any place on it are
unsupported. Start the search from an original drawing instead.

The park’s [walk middle rule](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/walk_middle.py)
joins the halfway places of two kerbs and marks the middle of that join.
It works in plan even when both kerbs lack heights. A height between
vertices needs both samples. A `missing_height` gap names the source
kerb in `about`. The walk remains the subject.

The [walk outline rule](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/walk_outline.py)
follows the left kerb, the right kerb backwards and the first place again
to close the ring. Calling `own_crossings` on the ring catches crossings
between the joins. Check each kerb separately for extent. One collapsed
kerb can still leave a simple triangle.

## Order and follow links

Import `in_order` and `reachable` from `loxodrome.rules`. If `beside` lists
walks, `side = in_order(walk.beside)` copies them in ascending id order.
Check for an empty list before reading `side[0].pace`. Repeats stay.
Use `in_order(side, key=lambda w: -w.pace)` for highest pace first with
ties by ascending id. A missing pace then leaves a gap.

For all other walks connected by those links, use
`others = reachable(walk, lambda w: w.beside)` and measure `len(others)`.
Each appears once, by fewest steps and then id, even on cycles.
A dead end must supply an empty list. A missing link leaves a gap.
With `steps=3`, a new destination from the third layer also gives a gap.
A step limit never turns an incomplete count into an exact answer.

[Test a rule](test.md) · [Rule reference](rules.rst)
