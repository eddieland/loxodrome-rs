"""A bare ratio still represents a fraction when it arrives at pct."""

from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, Slope, m, mm

from tests.test_plain_build import compile_rule
from tests.test_units_build import GRADE, both

IMPORTS = "from loxodrome.rules import deg, dm2, m, ms, pct\n"
FIX = r"write slope\(mm\(60\), m\(1\)\)"


def grade(body: str, expression: str, helper: str = "") -> str:
    source = IMPORTS + GRADE.replace("@rule", helper + "\n@rule")
    source = source.replace("    if chute.is_wet:", body + "\n    if chute.is_wet:")
    return source.replace("READING", expression).replace("EXPECT", "")


@pytest.mark.parametrize(
    "division",
    [
        "mm(60) / m(1)",
        "ms(60) / s(1)",
        "dm2(6) / dm2(100)",
        "m_per_s(6) / m_per_s(100)",
        "mm_per_m(6) / mm_per_m(100)",
        "deg(6) / deg(100)",
    ],
)
def test_saved_ratio(tmp_path: Path, division: str) -> None:
    with pytest.raises(TypeError, match=FIX):
        exec(IMPORTS + "from loxodrome.rules import mm, s, m_per_s, mm_per_m\n" + f"r = {division}\npct(r) <= pct(5)")
    with pytest.raises(SchemaError, match=FIX):
        compile_rule(tmp_path, grade(f"    r = {division}", "pct(r)"))


@pytest.mark.parametrize(
    ("body", "expression", "helper"),
    [
        ("    r: float = mm(60) / m(1)", "pct(r)", ""),
        ("", "pct(drop())", "def drop() -> float:\n    return mm(60) / m(1)\n"),
        ("", "pct(keep(mm(60) / m(1)))", "def keep(v: float) -> float:\n    return v\n"),
        ("", "read(mm(60) / m(1))", "def read(v: float) -> Slope:\n    return pct(v)\n"),
        ("    r = 4.0 if chute.is_wet else mm(60) / m(1)", "pct(r)", ""),
        ("    first, r = (4.0, mm(60) / m(1))", "pct(r)", ""),
        ("    r = [mm(60) / m(1)]", "pct(r[0])", ""),
        ("    r = 4.0\n    if not chute.is_wet:\n        r = mm(60) / m(1)", "pct(r)", ""),
        ("    r = mm(60) / m(1)", "r * pct", ""),
        ("    r = mm(60) / m(1)", "pct(min(r, 4.0))", ""),
        ("    r = mm(60) / m(1)", 'Slope(r, "pct")', ""),
        ("    rs = [4.0]\n    alias = rs\n    alias.append(mm(60) / m(1))", "pct(rs[1])", ""),
        ("    rs = [4.0]\n    rs[0] = mm(60) / m(1)", "pct(rs[0])", ""),
        ("    rs = [mm(60) / m(1)]", "pct(min(r for r in rs))", ""),
        ("    r = 4.0\n    for i, v in enumerate([mm(60) / m(1)]):\n        r = v", "pct(r)", ""),
        ("    r = 4.0\n    for x, y in ((4.0, mm(60) / m(1)), (4.0, 5.0)):\n        r = y", "pct(r)", ""),
        ("    rs = [r for r in [mm(60) / m(1)]]", "pct(rs[0])", ""),
        ("    first, r = pair()", "pct(r)", "def pair() -> tuple[float, float]:\n    return (4.0, mm(60) / m(1))\n"),
    ],
)
def test_ratio_reaches_percent(tmp_path: Path, body: str, expression: str, helper: str) -> None:
    with pytest.raises(SchemaError, match=FIX):
        compile_rule(tmp_path, grade(body, expression, helper))


def test_percentage_points_and_ratios_are_distinct(tmp_path: Path) -> None:
    body = "    r, points = (mm(60) / m(1), 5.0)"
    helper = "def points_of(r: float) -> float:\n    return r * 100\n"
    both(tmp_path, grade(body, "pct(points) + pct(points_of(r)) + pct(6 / 2)", helper))


def test_named_percentage_constructor() -> None:
    with pytest.raises(TypeError, match=FIX):
        Slope(mm(60) / m(1), "pct")
