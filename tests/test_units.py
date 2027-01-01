"""Unit objects and the arithmetic of invented park readings."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import (
    Length,
    Quantity,
    bearing,
    cm,
    deg,
    dm2,
    km,
    m,
    m_per_s,
    mdeg,
    meters,
    mm,
    mm_per_m,
    pct,
    s,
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
    assert (m(7) / s(3)).count(m_per_s) == (7e6 / 3000) / 1000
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
    assert grade.over(m(2)) == mm(100)
    assert grade.over(um(1)).count(um) == 0.05


def test_directions() -> None:
    assert bearing(359).turn_to(bearing(1)) == deg(2)
    assert bearing(1).turn_to(bearing(359)) == deg(-2)
    assert bearing(180).turn_to(bearing(0)) == deg(180)
    assert bearing(-721).count(deg) == 359
    assert bearing(720) == bearing(-1e-16) == bearing(0)
    assert bearing(deg(350)) + deg(20) == bearing(10)
    assert not hasattr(deg(350), "turn_to")
    assert not hasattr(deg(350), "bearing")
    assert bearing(1) + mdeg(1) == bearing(1.001)
    assert bearing(180.123456789).turn_to(bearing(0.123456789)) == deg(180)
    assert bearing(0.123456789).turn_to(bearing(180.123456789)) == deg(180)
    assert bearing(359.9999999995) == bearing(0)


def test_metric_printing() -> None:
    assert str(m(1234.5678)) == "1234.5678 m"
    assert str(Length(1, "in")) == "2.54 cm"
    assert str(mm(0)) == "0 um"
    assert str(s(0)) == "0 ms"
    assert str(m(0) * m(1)) == "0 dm2"
    assert str(m_per_s(0)) == "0 mm/s"
    assert str(deg(0)) == "0 mdeg"
    assert str(pct(0)) == "0 mm per m"
    assert str(mm_per_m(1) / 7) == "0.14285714285714285 mm per m"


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
    source.write_text("""from loxodrome.rules import AreaSize, Speed, bearing, deg, m, m2, mm, pct, s, slope
distance = m(1)
area: AreaSize = distance * distance
speed: Speed = distance / s(1)
ratio: float = distance / distance
distance.count(mm)
distance.count(pct)
area.count(mm)
speed.count(m2)
slope(distance, s(2))
wrong = distance == deg(1)
same = distance == mm(1)
area_ratio: float = area / area
distance.count()
bearing(5).count()
""")
    result = subprocess.run(
        [sys.executable, "-m", "mypy", "--no-color-output", "--strict", str(source)], capture_output=True, text=True
    )
    assert result.returncode == 1
    assert [int(line.split(":")[1]) for line in result.stdout.splitlines() if ": error:" in line] == [
        7,
        8,
        9,
        10,
        11,
        14,
        15,
    ], result.stdout
    if pyright := shutil.which("pyright"):
        result = subprocess.run(
            [pyright, "--pythonpath", sys.executable, "--outputjson", str(source)], capture_output=True, text=True
        )
        diagnostics = json.loads(result.stdout)["generalDiagnostics"]
        assert sorted({item["range"]["start"]["line"] + 1 for item in diagnostics if item["severity"] == "error"}) == [
            7,
            8,
            9,
            10,
            11,
            14,
            15,
        ], diagnostics


def test_pasteable_readings() -> None:
    from loxodrome import rules

    assert repr(m(5)) == "m(5)"
    assert repr(um(1) / 2) == "um(0.5)"
    assert repr(bearing(1.001)) == "bearing(1.001)"
    assert str(m(5)) == "5 m"
    for reading in (m(5), um(1) / 2, mm(0), bearing(1.001), pct(5), m(3) * mm(1), s(1), m_per_s(2), deg(1)):
        assert eval(repr(reading), vars(rules)) == reading
    assert um(9007199254740991).count(um) == 9007199254740991
