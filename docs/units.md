# Measure a park in Python

Write `m(5)` for five metres. The spelling `5 * m` works too. A unit on a
recorded number means one unit times that number, and nothing is rounded.
`pct(chute.grade)` keeps a recorded 5.04 and fails an exact limit of `pct(5)`.
Only the limit rounds, in the way that it says.
In a rule that returns `Measured` instead of `Result`, `mm`, `meters`, `Length`
and your schema's own quantities still round to whole base units as in 0.1.1,
also in the helpers that it calls. A constant that would lose digits by that is
refused if it comes from the file of a rule that returns `Result`.

```python
from loxodrome.rules import Length, bearing, cm, deg, km, m, mm, mm_per_m, pct, slope, um

d = m(5)
assert d == cm(500) == km(0.005)
assert repr(d) == "m(5)" and str(d) == "5 m"
assert repr(um(1) / 2) == "um(0.5)"
assert d.count(mm) == d.count("mm") == 5000
assert mm(50) / m(1) == 0.05
grade = slope(mm(50), m(1))
assert grade.show(mm_per_m) == "50 mm per m"
assert grade.show(pct) == "5 %"
assert grade.over(m(2)) == mm(100)
assert slope(mm(60), m(1)) == pct(6)
assert bearing(359).turn_to(bearing(1)) == deg(2)
assert bearing(350) + deg(20) == bearing(10)
ds = [m(1), mm(300)]
assert sum(ds, Length.zero()) == mm(1300)
assert sorted(ds) == [min(ds), max(ds)]
assert abs(ds[1] - ds[0]) == mm(700)
```

Multiplication and division go left to right. `6 / 2 * m` gives three
metres. `6 / (2 * m)` asks for inverse length and is refused. Scale a
length with a bare number, or divide it by one. Give the other operand
a unit to add, subtract or compare. Test `d > Length.zero()` instead of
`d > 0` or `if d`. The zero also gives an empty sum its type.

| Reading | Import from `loxodrome.rules` | How to get one |
| --- | --- | --- |
| Length | `um`, `mm`, `cm`, `m`, `km`, `meters` | A line’s length |
| Duration | `ms`, `s` | Elapsed time |
| AreaSize | `dm2`, `m2` | Multiply two lengths or call `area(pit)` on a polygon |
| Speed | `mm_per_s`, `m_per_s` | Divide a length by a duration |
| Slope | `mm_per_m`, `pct` | Call `slope(fall, run)` with two lengths |
| Angle | `mdeg`, `deg` | A clockwise turn is positive. The shortest turn is in (−180°, 180°]. |
| Bearing | `bearing` | A direction from north in [0°, 360°). Add an angle or use `a.turn_to(b)`. |

Divide two built-in quantities of the same kind for a plain number. A zero
divisor leaves an `arithmetic` gap. The older `part_of` still gives zero.
For schema quantities, keep using `part_of`.

Write the limit as `pct(5)` and measure with `slope(fall, run)`. A fall of
50.4 mm in 1 m gives 5.04%, over an exact 5% limit.
Slope, speed, area and angle units take a literal, a module constant made
of numeric literals or a number column read directly. For calculations,
use the operations in the table. Lengths and durations can take calculations
such as `mm(2 * n)`. To share a known amount, write `deg(360) / n`.

A number written in the source has to come to whole base units (the first
unit in each row). `pct(5.04)` does not build, and the error names the nearest
number that `pct` can hold, 5. Write `mm_per_m(50.4)`, since a call of the
base unit itself keeps a fraction. So does arithmetic in a module constant,
as in `TURN = deg(360 / 7)`. Python works out `EXAMPLES`, which can
expect `pct(5.04)`.

Python prints metric lengths with all their digits and zero in the base
unit. A finding uses the unit of its limit. Paste `repr(d)` into a rule.

Keep magnitudes below 2⁵³ in the base unit (first in each row). Bearings
wrap into one turn before rounding to the nearest nanodegree. A tie goes
to the even nanodegree. A product or ratio holds about
15 digits, so an area of 10,000 m² is indistinguishable from one a square
micrometre smaller, and a slope times a length can fall a hair beside a half.

## Check a chute

For a one-metre-wide chute and a two-second ride, check the grade,
plan area and average speed. A missing height leaves a gap.

```python
from loxodrome.rules import (
    AreaSize,
    AtLeast,
    AtMost,
    Drawn,
    Example,
    Gap,
    Result,
    Skip,
    Slope,
    Speed,
    check,
    dm2,
    draw,
    fails,
    height_at,
    limit,
    m,
    m2,
    m_per_s,
    mm,
    pct,
    rule,
    s,
    slope,
)

from tests.park.kinds import Chute


@rule("chute.ride", version=1, severity="error")
def ride(
    chute: Chute,
    grade_pct: AtMost[Slope] = limit(pct(5), exact=True, why="Gentle descent"),
    room_m2: AtLeast[AreaSize] = limit(m2(1), exact=True, why="Landing space"),
    speed_m_per_s: AtMost[Speed] = limit(m_per_s(3), round_to=m_per_s(1), why="Ride speed"),
) -> Result:
    """Check a downhill ride on a chute one metre wide."""
    run = chute.length()
    if run.count(mm) < 300:
        return Skip("short step")
    fall = height_at(chute, chute.start()) - height_at(chute, chute.end())
    if fall / run < 0:
        return Gap("cannot_measure", chute)
    return check(slope(fall, run) <= grade_pct, run * m(1) >= room_m2, run / s(2) <= speed_m_per_s)


def ride_on(run_m: float, fall_mm: float) -> Drawn:
    return draw(Chute, "C", geometry=[(0, 0, mm(fall_mm)), (run_m, 0, mm(0))])


EXAMPLES = [
    Example("Gentle", [ride_on(1.1, 50)]),
    Example("Steep", [ride_on(1.1, 60)], fails("C", pct(5.5), at=(0, 0)).within(pct(0.1)).breaking("grade_pct")),
    Example("Small", [ride_on(0.8, 0)], fails("C", m2(0.8), at=(0, 0)).within(dm2(1)).breaking("room_m2")),
    Example("At speed", [ride_on(6, 0)]),
    Example("Fast", [ride_on(8, 0)], fails("C", m_per_s(4), at=(0, 0)).breaking("speed_m_per_s")),
]
```

Keep the unit at the end of each [limit or setting](plain-checks.md).
Use `exact=True` for the full reading. `round_to` takes a positive step in
that unit, such as `pct(0.5)`, with halves away from zero. Settings have no
rounding option. These units need rule format 4, which 0.1.1 refuses.

These types need no quantity tables. `Area` still names a drawing.
If your schema declares its own type, including `[quantity.Angle]`,
use its class from `kinds` with its own unit strings. Keep the two
types separate. See the [five park conversions](units-park.md).
