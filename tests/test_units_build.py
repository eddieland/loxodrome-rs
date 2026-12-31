"""Exercise rule declarations, measurements and arithmetic as Python and Wasm."""

import importlib
import json
import re
from pathlib import Path

import pytest
from loxodrome.rules import Angle, AreaSize, Duration, Length, Quantity, SchemaError, Slope, Speed, core, settings
from loxodrome.rules.check import check
from loxodrome.rules.schema import schema_of

from tests.test_plain_build import SCHEMA, compile_rule

RULE = '''
from loxodrome.rules import (AtMost, Result, check, limit, rule, setting, Example, draw, fails, no_verdict,
    bearing, Length, Duration, AreaSize, Slope, Speed, Angle, mm, m, s, mm_per_m, m_per_s, dm2, deg, slope, um)
from tests.park.kinds import Chute

@rule("chute.measure", version=1, severity="error")
def measure(
    chute: Chute,
    max_UNIT: AtMost[KIND] = limit(UNIT(5), PRECISION, range=(UNIT(1), UNIT(10)), why="Top end"),
    extra_UNIT: KIND = setting(UNIT(2), range=(UNIT(0), UNIT(3)), why="Allowance"),
) -> Result:
    """Check a park measurement with an allowance."""
    value = READING
    if chute.is_wet:
        value = value - UNIT(1)
    return check(value + extra_UNIT <= max_UNIT)

EXAMPLES = [
    Example("high", [draw(Chute, "C", [(0,0), (1,0)], is_wet=False)], fails("C", UNIT(6), at=(0,0))),
    Example("at the limit", [draw(Chute, "C", [(0,0), (1,0)], is_wet=True)]),
]
'''


def both(tmp_path: Path, source: str) -> None:
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    section = core.rule_section(wasm)
    assert json.loads(section)["format"] == 4
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, section) == [(example.name, []) for example in rule.examples]


@pytest.mark.parametrize(
    ("kind", "symbol", "expression"),
    [
        ("Length", "mm", "4 * mm"),
        ("Duration", "s", "s(4)"),
        ("AreaSize", "dm2", "m(1) * mm(40)"),
        ("Speed", "m_per_s", "m(8) / s(2)"),
        ("Slope", "mm_per_m", "slope(mm(4), m(1))"),
        ("Angle", "deg", "bearing(359).turn_to(bearing(3))"),
    ],
)
@pytest.mark.parametrize("precision", ["exact=True", "round_to=UNIT(1)"])
def test_types(tmp_path: Path, kind: str, symbol: str, expression: str, precision: str) -> None:
    source = RULE.replace("PRECISION", precision).replace("KIND", kind).replace("UNIT", symbol)
    both(tmp_path, source.replace("READING", expression))


GRADE = '''
from loxodrome.rules import (AtMost, Result, check, limit, rule, Example, draw, fails, no_verdict,
    Length, Slope, mm, mm_per_m, slope, um, s, m_per_s)
from tests.park.kinds import Chute

@rule("chute.edge", version=1, severity="error")
def edge(chute: Chute, max_mm_per_m: AtMost[Slope] = limit(
    mm_per_m(500), round_to=mm_per_m(1), why="A gentle slope"
)) -> Result:
    """Check the fall on a measured stretch."""
    if chute.is_wet:
        return check(mm_per_m(501) <= max_mm_per_m)
    return check(READING <= max_mm_per_m)

EXAMPLES = [
    Example("edge", [draw(Chute, "C", [(0, 0), (1, 0)], is_wet=False)], EXPECT),
    Example("high", [draw(Chute, "W", [(0, 0), (1, 0)], is_wet=True)], fails("W", mm_per_m(501), at=(0, 0))),
]
'''


@pytest.mark.parametrize(
    "expression",
    [
        "slope(mm(1), Length.zero())",
        "mm_per_m(1) * (mm(1) / Length.zero())",
        "mm_per_m(1) * ((mm(1) / s(0)).count(m_per_s))",
    ],
)
def test_zero_run(tmp_path: Path, expression: str) -> None:
    both(tmp_path, GRADE.replace("READING", expression).replace("EXPECT", 'no_verdict("C", "arithmetic")'))


def test_constants_and_reach(tmp_path: Path) -> None:
    source = GRADE.replace("@rule", "FLAT = Length.zero()\n@rule").replace("version=1", "version=1, reach=500 * mm")
    both(tmp_path, source.replace("READING", "slope(FLAT, mm(1))").replace("EXPECT", ""))


@pytest.mark.parametrize(("value", "base"), [("um(0.5)", 0.5), ("0.5 * um", 0.5)])
def test_fractional_reach(tmp_path: Path, value: str, base: float) -> None:
    source = GRADE.replace("version=1", f"version=1, reach={value}")
    _, wasm = compile_rule(tmp_path, source.replace("READING", "mm_per_m(0)").replace("EXPECT", ""))
    assert json.loads(core.rule_section(wasm))["rule"]["reach"]["count"] == base


@pytest.mark.parametrize(("fall", "run"), [(506506, 1012000), (500500, 1000000)])
def test_scale_first(tmp_path: Path, fall: int, run: int) -> None:
    new = GRADE.replace("READING", f"slope(um({fall}), um({run}))")
    both(tmp_path, new.replace("EXPECT", 'fails("C", mm_per_m(501), at=(0, 0))'))
    old = GRADE.replace("READING", f'mm_per_m(1) * round(um({fall}).count("mm") / um({run}).count("m"))')
    both(tmp_path, old.replace("EXPECT", ""))


@pytest.mark.parametrize(
    ("step", "fall"), [("mm_per_m(2)", 500.9), ("4 * mm_per_m", 501.9), ("0.5 * mm_per_m", 500.24)]
)
def test_step(tmp_path: Path, step: str, fall: float) -> None:
    """A reading just below half a step passes, and half a step fails."""
    high = GRADE.replace("round_to=mm_per_m(1)", "round_to=" + step).replace("mm_per_m(501)", "mm_per_m(504)")
    both(tmp_path, high.replace("READING", f"mm_per_m({fall})").replace("EXPECT", ""))
    count = float(step.replace("mm_per_m", "").strip(" *()"))
    found = f'fails("C", mm_per_m({500 + count}), at=(0, 0))'
    both(tmp_path, high.replace("READING", f"mm_per_m({500 + count / 2})").replace("EXPECT", found))


def test_step_that_misses_the_limit(tmp_path: Path) -> None:
    file = tmp_path / "step.py"
    file.write_text(GRADE.replace("round_to=mm_per_m(1)", "round_to=7 * mm_per_m"))
    with pytest.raises(SchemaError, match="no multiple of its step"):
        settings.read(file)


def test_guide(tmp_path: Path) -> None:
    guide = Path("docs/units.md").read_text()
    assert guide.count("5 * m") == 1
    examples, ride = re.findall(r"^```python\n(.*?)^```", guide, re.M | re.S)
    assert "m(5)" in examples and "5 * m" not in examples
    exec(examples, {})
    both(tmp_path, ride)


def test_the_scales_are_those_of_the_contract() -> None:
    """The engine reads the same list, where a layout has no table."""
    page = json.loads(Path("tests/contract/units-4.json").read_text())
    assert page == {kind.__name__: kind.units for kind in (Length, Duration, AreaSize, Speed, Slope, Angle)}


def test_schema_keeps_its_own_slope(tmp_path: Path) -> None:
    from tests.test_settings_decorator import command

    (tmp_path / "schema.toml").write_text("""name = "park"
version = 1
crs = "OGC:CRS84"
[quantity.Slope]
units = {pct = 1}
[kind.Ramp]
about = "An invented ramp."
[kind.Ramp.grade]
about = "Its surveyed grade."
holds = "Slope"
unit = "pct"
""")
    rules = tmp_path / "rules"
    rules.mkdir()
    rule = rules / "grade.py"
    own = '''from loxodrome.rules import AtMost, Example, Result, check, draw, fails, limit, rule
from kinds import Ramp, Slope


@rule("ramp.grade", version=1, severity="error")
def grade(ramp: Ramp, max_pct: AtMost[Slope] = limit(Slope(5, "pct"), exact=True, why="Gentle")) -> Result:
    """A ramp must have a gentle slope."""
    return check(ramp.grade <= max_pct)


EXAMPLES = [
    Example("gentle", [draw(Ramp, "A", grade=Slope(5, "pct"))]),
    Example("steep", [draw(Ramp, "A", grade=Slope(6, "pct"))], fails("A", Slope(6, "pct"))),
]
'''
    rule.write_text(own)
    command(tmp_path, "compile", str(rule.relative_to(tmp_path)), "--out", "own.wasm")
    mixed = own.replace("limit, rule", "limit, pct, rule").replace('Slope(5, "pct")', "pct(5)")
    rule.write_text(mixed)
    assert "cannot mix" in command(tmp_path, "check", ".", "--text", status=1)


@pytest.mark.parametrize("kind", [Duration, AreaSize, Speed, Slope, Angle])
def test_no_column_of_a_later_kind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: type[Quantity]) -> None:
    """A map rounds a column when it is read, so a rule gives such a number its unit."""
    from tests.test_schema import _loaded

    name, unit = kind.__name__, list(kind.units)[-1]
    schema = f"""name = "park"
version = 1
crs = "OGC:CRS84"
[kind.Ramp]
about = "An invented ramp."
[kind.Ramp.reading]
about = "Survey."
holds = "{name}"
unit = "{unit}"
"""
    advice = (
        f"Ramp.reading holds {name}, which a column cannot do yet. "
        f'Record holds = "number" and write {unit.replace("/", "_per_")}(ramp.reading) in the rule'
    )
    with pytest.raises((SchemaError, ValueError), match=re.escape(advice)):
        _loaded(schema, tmp_path)
    # Neither can a module of kinds written by hand.
    kinds = f"""from loxodrome.rules import {name}, Schema, Thing, value
SCHEMA = Schema("park", version=1, limits_by=())
class Ramp(Thing):
    "An invented ramp."
    reading: {name} = value(unit="{unit}")
    "Survey."
"""
    (tmp_path / f"later_{name}.py").write_text(kinds)
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(SchemaError, match=re.escape(advice)):
        schema_of(importlib.import_module(f"later_{name}"))
    own = schema.replace("[kind.Ramp]", f'[quantity.{name}]\nunits = {{ small = 1, "{unit}" = 7 }}\n[kind.Ramp]', 1)
    loaded = _loaded(own, tmp_path)
    [column] = loaded.properties
    assert column.type is not kind and column.type.units[unit] == 7


@pytest.mark.parametrize(
    ("reading", "reason"),
    [
        ("mm_per_m(mm(5).count(m_per_s))", "m_per_s measures Speed, not Length"),
        ('mm_per_m((deg(359) + SurveyAngle(1, "deg")).count(deg))', "cannot mix"),
    ],
)
def test_compiler_rejects_mixed_units(tmp_path: Path, reading: str, reason: str) -> None:
    imports = "from loxodrome.rules import deg\nfrom tests.park.kinds import Angle as SurveyAngle\n"
    with pytest.raises(SchemaError, match=reason):
        compile_rule(tmp_path, imports + GRADE.replace("READING", reading).replace("EXPECT", ""))


def test_part_of_still_returns_zero(tmp_path: Path) -> None:
    both(tmp_path, GRADE.replace("READING", "mm_per_m(1) * (mm(1).part_of(Length.zero()))").replace("EXPECT", ""))


@pytest.mark.parametrize("reading", ["mm(1)", "s(1)", "dm2(1)", "m_per_s(1)", "mm_per_m(1)", "deg(1)"])
def test_ratios(tmp_path: Path, reading: str) -> None:
    imports = "from loxodrome.rules import dm2, deg\n"
    source = imports + GRADE
    for factor, expect in [(1, 'fails("C", mm_per_m(501), at=(0, 0))'), (0, 'no_verdict("C", "arithmetic")')]:
        ratio = f"mm_per_m(1) * (({reading} * 501) / ({reading} * {factor}))"
        both(tmp_path, source.replace("READING", ratio).replace("EXPECT", expect))


@pytest.mark.parametrize(
    "reading",
    [
        "slope(mm(501), m(1)).over(m(1)).count(mm)",
        "(bearing(deg(350)) + deg(20)).count(deg) + 491",
        "bearing(180).turn_to(bearing(0)).count(deg) + 321",
        "501 if bearing(-1e-16) == bearing(0) else 0",
        "501 if bearing(1) + mdeg(1) == bearing(1.001) else 0",
        "501 if bearing(180.123456789).turn_to(bearing(0.123456789)) == deg(180) else 0",
        "501 if um(0.5) == um(1) / 2 else 0",
    ],
)
def test_grade_and_bearings(tmp_path: Path, reading: str) -> None:
    source = "from loxodrome.rules import bearing, deg, m, mdeg\n" + GRADE
    both(
        tmp_path,
        source.replace("READING", f"mm_per_m(1) * ({reading})").replace(
            "EXPECT", 'fails("C", mm_per_m(501), at=(0,0))'
        ),
    )


@pytest.mark.parametrize(
    ("expression", "advice"),
    [
        ("width / 2 * m", "already a Length, leave out * m"),
        ("m * m", "Give each unit a number"),
        ("10 / width", "inverse unit"),
        ("bearing(350) < bearing(10)", "turn_to"),
        ("bearing(350) - bearing(10)", "turn_to"),
        ("bearing(350) * 2", "turn_to"),
    ],
)
def test_advice(tmp_path: Path, expression: str, advice: str) -> None:
    declarations = "from loxodrome.rules import bearing, m\nwidth = m(5)\n"
    with pytest.raises(TypeError) as python:
        exec(declarations + expression, {})
    assert advice in str(python.value)
    source = declarations + GRADE.replace("READING", f"mm_per_m({expression})").replace("EXPECT", "")
    with pytest.raises(SchemaError) as compiler:
        compile_rule(tmp_path, source)
    assert str(python.value) in str(compiler.value)


def test_unit_product_precedence(tmp_path: Path) -> None:
    source = "from loxodrome.rules import m\n" + GRADE
    reading = "mm_per_m(1) * ((6 / 2 * m).count(m) + (5 * m).count(m) + 493)"
    both(tmp_path, source.replace("READING", reading).replace("EXPECT", 'fails("C", mm_per_m(501), at=(0, 0))'))


def test_schema_keeps_part_of(tmp_path: Path) -> None:
    from tests.park.kinds import Weight

    load = Weight(1, "kg")
    assert load.part_of(load) == 1.0
    with pytest.raises(TypeError, match="part_of"):
        load / load  # pyrefly: ignore[unsupported-operation]
    source = "from tests.park.kinds import Weight\n" + GRADE
    ratio = 'mm_per_m(Weight(1, "kg") / Weight(1, "kg"))'
    with pytest.raises(SchemaError, match="part_of"):
        compile_rule(tmp_path, source.replace("READING", ratio).replace("EXPECT", ""))


@pytest.mark.parametrize(
    ("expression", "advice"),
    [
        ("m(5) < deg(2)", "angles with deg(5)"),
        ("m(2) * m(3) > m(1)", "compare the area with m2(5)"),
        ("slope(mm(60), m(1)) > 5", "pct(5)"),
        ("m(5).count()", "count(mm)"),
    ],
)
def test_repairs(tmp_path: Path, expression: str, advice: str) -> None:
    imports = "from loxodrome.rules import deg, m, mm, pct, slope\n"
    with pytest.raises(TypeError) as python:
        exec(imports + expression, {})
    assert advice in str(python.value)
    source = "from loxodrome.rules import deg, m, pct\n" + GRADE
    with pytest.raises(SchemaError) as compiler:
        compile_rule(tmp_path, source.replace("READING", f"({expression})").replace("EXPECT", ""))
    assert advice in str(compiler.value)


def test_ratio_needs_a_grade(tmp_path: Path) -> None:
    source = "from loxodrome.rules import m\n" + GRADE
    with pytest.raises(SchemaError, match=r"slope\(fall, run\)"):
        compile_rule(tmp_path, source.replace("READING", "mm(60) / m(1)").replace("EXPECT", ""))


def test_area_is_not_a_length(tmp_path: Path) -> None:
    source = "from loxodrome.rules import m\n" + GRADE.replace("AtMost[Slope]", "AtMost[Length]")
    source = source.replace("max_mm_per_m", "max_mm").replace("mm_per_m(", "mm(").replace("EXPECT", "")
    with pytest.raises(SchemaError, match=r"m2\(5\)"):
        compile_rule(tmp_path, source.replace("READING", "m(2) * m(3)"))
