"""First-try cases and type probes for surface.py, run as a script."""

from typing import TYPE_CHECKING

from loxodrome.rules import meters
from loxodrome.rules import mm as old_mm
from surface import (
    AreaSize,
    AtMost,
    Length,
    Slope,
    Speed,
    Weight,
    dm2,
    g,
    kg,
    m,
    m_per_s,
    mm,
    mm_per_m,
    pct,
    reading,
    seconds,
    slope,
)
from typing_extensions import assert_type


def examples(ds: list[Length]) -> None:
    """Check positive cases, including the two different empty reductions."""
    clearance = m(1) + mm(25)
    assert clearance.count(mm) == 1025
    total = sum(ds, Length.zero())
    longest = max(ds, default=None)
    assert_type(total, Length)
    assert_type(longest, Length | None)
    assert (total, longest) == ((mm(1500), m(1)) if ds else (Length.zero(), None))
    assert kg(2) + g(50) == g(2050)
    assert mm(999.5).nearest(mm(1)) == m(1)
    assert mm(-2.5).nearest(mm(1)) == mm(-3)
    assert (mm(1) - m(1)).nonnegative() == Length.zero()
    assert (mm(0.001) / 2).count(mm) == 0.0005
    assert (m(2) * m(3)).count(dm2) == 600
    assert_type(m(2) * m(3), AreaSize)
    assert_type(m(2) / seconds(1), Speed)
    assert (m(2) / seconds(4)).count(m_per_s) == 0.5
    assert mm(50) / m(1) == 0.05
    grade = slope(mm(50), m(1))
    assert grade.show(pct) == "5 %"
    assert grade.show(mm_per_m) == "50 mm per m"
    limit = AtMost[Slope]("max_grade_mm_per_m")
    assert reading(grade).at_most(limit) == (grade, limit)
    assert sorted([m(1), mm(250)]) == [mm(250), m(1)]
    assert abs(mm(-100)).between(mm(1), mm(100))
    assert m(1).clamp(mm(0), mm(200)) == mm(200)
    assert 5 * m == m(5)
    try:
        slope(mm(1), Length.zero())
    except ZeroDivisionError:
        pass
    else:
        raise AssertionError("missing zero-run gap signal")


def trial_ties() -> None:
    """Replay the two agents' arithmetic at a known half step."""
    for sign in (-1, 1):
        fall, run = old_mm(sign * 500.5), meters(1)
        temporary = (meters(1) * fall.part_of(run)).rounded("mm")
        assert int(temporary.count("mm")) == sign * 500
        raw = slope(mm(sign * 500.5), m(1))
        assert raw.nearest(mm_per_m(1)) == mm_per_m(sign * 501)


if TYPE_CHECKING:

    def mistakes(x: Length, y: Weight, z: Length | None, limit: AtMost[Slope]) -> None:
        """Each line must fail both checkers. Remove the ignores to inspect the messages."""
        x + y  # type: ignore[operator]
        x + z  # type: ignore[operator]
        x.count(kg)  # type: ignore[arg-type]
        reading(x).at_most(limit)  # type: ignore[arg-type]
        x + 1  # type: ignore[operator]
        x * y  # type: ignore[operator]


if __name__ == "__main__":
    examples([])
    examples([m(1), mm(500)])
    trial_ties()
