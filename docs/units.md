# Measure a park in Python

A five metre chute is `m(5)` or `5 * m`. Either spelling rounds once to
whole micrometres. Arithmetic keeps fractions until you ask for rounding.

```python
from loxodrome.rules import Length, cm, deg, km, m, meters, mm, mm_per_m, pct, slope

d = m(5)
assert d == 5 * m == meters(5) == cm(500) == km(0.005)
assert mm(300) == 300 * mm
assert d.count(mm) == d.count("mm") == 5000
assert 6 / 2 * m == m(3)
assert mm(50) / m(1) == 0.05
grade = slope(mm(50), m(1))
assert grade.show(mm_per_m) == "50 mm per m"
assert grade.show(pct) == "5 %"
assert deg(359).turn_to(deg(1)) == deg(2)
assert deg(-1).bearing() == deg(359)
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
| Duration | `ms`, `s`, `seconds` | Elapsed time |
| AreaSize | `dm2`, `m2` | Multiply two lengths or call `pit.geometry.size()` on a polygon |
| Speed | `mm_per_s`, `m_per_s` | Divide a length by a duration |
| Slope | `mm_per_m`, `pct` | Call `slope(fall, run)` with two lengths |
| Angle | `mdeg`, `deg` | Use `bearing()` for [0°, 360°) and `turn_to(other)` for (−180°, 180°] |

Use a ratio for a plain number and a slope for a grade limit. A zero
divisor leaves an `arithmetic` gap. The older `part_of` still gives zero.
Format slopes with `show` in Python after judging. Clockwise turns are
positive. An exact reversal gives +180°.

## Check a chute

For a one-metre-wide chute and a two-second ride, check the grade,
plan area and average speed. A missing height leaves a gap.

```python
from loxodrome.rules import AreaSize, AtLeast, AtMost, Drawn, Example, Gap, Result, Skip, Slope, Speed
from loxodrome.rules import check, dm2, draw, fails, height_at, limit, m, m2, m_per_s, mm, pct, rule, seconds, slope
from tests.park.kinds import Chute


@rule("chute.ride", version=1, severity="error")
def ride(
    chute: Chute,
    grade_pct: AtMost[Slope] = limit(5 * pct, exact=True, why="Gentle descent"),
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
    return check(slope(fall, run) <= grade_pct, run * m(1) >= room_m2, run / seconds(2) <= speed_m_per_s)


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
Use `exact=True` for the full reading. Format 3 supports `round_to` of
one named unit, with halves away from zero. Other positive steps need
format 4 in 0.2.0. Settings have no rounding option.

These types need no quantity tables. `Area` still names a drawing.
If your schema declares its own type, including `[quantity.Angle]`,
use its class from `kinds` with its own unit strings. Keep the two
types separate. See the [five park conversions](units-park.md).
