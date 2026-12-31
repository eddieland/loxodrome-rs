"""A refusal names what to write in the unit of the limit, for a quantity of the schema too."""

import ast
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, settings

RULE = """from loxodrome.rules import AtMost, {ours}Result, check, limit, rule
from kinds import Chute{own}


@rule("chute.some", version=1, severity="error")
def some(chute: Chute, {key}: AtMost[{kind}] = limit(5, why="Gentle")) -> Result:
    \"\"\"Some.\"\"\"
    return check({kind}(chute.size, "deg") <= {key})
"""


@pytest.mark.parametrize(
    ("kind", "key", "built_in", "says"),
    [
        ("Slope", "max_grade_pct", True, "pct(5)"),
        ("Slope", "max_grade_mm_per_m", True, "mm_per_m(5)"),
        ("Speed", "max_ride_m_per_s", True, "m_per_s(5)"),
        ("Length", "max_run_m", True, "m(5)"),
        ("Angle", "max_turn_deg", True, "deg(5)"),
        ("Angle", "max_turn_deg", False, 'Angle(5, "deg")'),
        ("Weight", "max_load_kg", False, 'Weight(5, "kg")'),
    ],
)
def test_a_number_without_its_unit(tmp_path: Path, kind: str, key: str, built_in: bool, says: str) -> None:
    file = tmp_path / "some.py"
    ours, own = (f"{kind}, ", "") if built_in else ("", f", {kind}")
    file.write_text(RULE.format(kind=kind, key=key, ours=ours, own=own))
    with pytest.raises(SchemaError) as refused:
        settings.read(file)
    assert str(refused.value).endswith(f"{key} is a {kind}, so give the number its unit: {says}")


def test_the_parameters_of_an_old_rule_can_be_copied(tmp_path: Path) -> None:
    file = tmp_path / "some.py"
    old = """limit=AtMost("max_load_kg", Weight, value=200, range=(100, 300), why="Hooks"),
    numbers=[Input("min_run_mm", Length, value=1000, why="Short")])"""
    text = RULE.format(kind="Weight", key="max_load_kg", ours="Input, Length, ", own=", Weight")
    file.write_text(text.replace('severity="error")', 'severity="error", ' + old))
    with pytest.raises(SchemaError) as refused:
        settings.read(file)
    _, _, given = str(refused.value).partition("give the rule ")
    assert given == (
        'max_load_kg: AtMost[Weight] = limit(Weight(200, "kg"), round_to=Weight(1, "kg"), '
        'range=(Weight(100, "kg"), Weight(300, "kg")), why="Hooks"), '
        'min_run_mm: Length = setting(mm(1000), why="Short")'
    )
    ast.parse(f"def some({given}): ...")


def test_an_exception_gives_its_number_a_unit(tmp_path: Path) -> None:
    file = tmp_path / "some.py"
    text = RULE.format(kind="Weight", key="max_load_kg", ours="When, ", own=", Weight")
    text = text.replace("limit(5, why", 'limit(Weight(5, "kg"), exact=True, why')
    file.write_text(text.replace('"error")', '"error", exceptions=[When({"x": True}, limits={"max_load_kg": 7})])'))
    with pytest.raises(SchemaError) as refused:
        settings.read(file)
    assert str(refused.value).endswith(
        'the exception for max_load_kg needs a number like the limit\'s own: Weight(7, "kg")'
    )
