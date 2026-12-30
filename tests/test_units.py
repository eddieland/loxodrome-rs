"""Unit objects and the arithmetic of invented park readings."""

import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import (
    Length,
    Quantity,
    cm,
    deg,
    dm2,
    km,
    m,
    m_per_s,
    meters,
    mm,
    mm_per_m,
    pct,
    seconds,
    slope,
    um,
)


def test_construction_and_arithmetic() -> None:
    assert 5 * m == m(5) == meters(5) == 500 * cm == km(0.005)
    assert 300 * mm == mm(300)
    assert (6 / 2 * m).count(mm) == m(3).count("mm") == 3000
    assert (mm(1) / 3).count(um) == 1000 / 3
    assert m(2) / m(5) == 0.4
    assert (cm(25) * m(2)).count(dm2) == 50
    assert (m(7) / seconds(3)).count(m_per_s) == (7e6 / 3000) / 1000
    assert m(1).part_of(Length.zero()) == 0
    ds = [cm(2), m(1), mm(5)]
    assert sum(ds, Length.zero()) == mm(1025)
    assert sum(ds[:0], Length.zero()) == Length.zero()
    assert sorted(ds) == [min(ds), abs(cm(-2)), max(ds)]
    for divisor in (0.0, -0.0):
        zero = Length.of_base(divisor)
        with pytest.raises(ZeroDivisionError):
            m(2) / zero
        with pytest.raises(ZeroDivisionError):
            slope(mm(1), zero)


def test_edges() -> None:
    grade = slope(mm(50), m(1))
    assert grade.show(pct) == "5 %"
    assert str(grade) == grade.show(mm_per_m) == "50 mm per m"
    assert slope(um(506506), um(1012000)).count(mm_per_m) == 500.5
    assert deg(359).turn_to(deg(1)) == deg(2)
    assert deg(1).turn_to(deg(359)) == deg(-2)
    assert deg(180).turn_to(deg(0)) == deg(180)
    assert deg(-721).bearing() == deg(359)
    assert deg(720).bearing() == deg(0)


class Load(Quantity):
    units = {"g": 1, "kg": 1000}


def test_wrong_units() -> None:
    assert Load(1, "kg") * 0.5 == Load(500, "g")
    with pytest.raises(TypeError, match=r"Length\.zero\(\)"):
        assert m(1) > 0  # type: ignore[operator]
    with pytest.raises(TypeError, match=r"Length\.zero\(\)"):
        bool(m(1))
    with pytest.raises(TypeError):
        assert m(2) == 2
    with pytest.raises(TypeError):
        m(1) + 2  # type: ignore[operator]
    with pytest.raises(TypeError):
        6 / (2 * m)  # type: ignore[operator]
    with pytest.raises(TypeError):
        m(1).count(pct)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        m(2) * Load(1, "g")  # type: ignore[operator]


def test_strict_units(tmp_path: Path) -> None:
    source = tmp_path / "units.py"
    source.write_text("""from loxodrome.rules import AreaSize, Speed, m, m2, mm, pct, seconds, slope
distance = m(1)
area: AreaSize = distance * distance
speed: Speed = distance / seconds(1)
ratio: float = distance / distance
distance.count(mm)
distance.count(pct)
area.count(mm)
speed.count(m2)
slope(distance, seconds(2))
""")
    result = subprocess.run([sys.executable, "-m", "mypy", "--strict", str(source)], capture_output=True, text=True)
    assert result.returncode == 1
    assert [int(line.split(":")[1]) for line in result.stdout.splitlines() if ": error:" in line] == [7, 8, 9, 10], (
        result.stdout
    )
