"""Only written or recorded numbers can supply a grade, speed, turn or area."""

import re
from pathlib import Path
from types import ModuleType

import pytest
from loxodrome.rules import SchemaError, m, mm

from tests.test_plain_build import SCHEMA, compile_rule
from tests.test_units_build import GRADE, both

IMPORTS = "from loxodrome.rules import deg, dm2, m, ms, pct\n"
FIX = r"slope\(fall, run\)"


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
    with pytest.raises(SchemaError, match=FIX):
        compile_rule(tmp_path, grade(f"    r = {division}", "pct(r)"))


@pytest.mark.parametrize(
    ("body", "expression", "helper"),
    [
        ("    r = mm(60) / m(1)\n    r *= 100", "pct(r)", ""),
        ("    r = 5.0", "pct(r)", ""),
        ("    POINTS = mm(60) / m(1)", "pct(POINTS)", "POINTS = 5.0\n"),
        ("", "pct(6 / 2)", ""),
        ("", "pct(POINTS)", "POINTS = abs(-2)\n"),
        ("", "pct(mm(60) / m(1))", ""),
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


def test_ratio_is_an_ordinary_number(tmp_path: Path) -> None:
    assert type(mm(60) / m(1)) is float
    body = "    r = mm(60) / m(1)\n    r *= 100\n    rs = [r, 5.0]\n    r = rs[1]"
    both(tmp_path, grade(body, "slope(mm(60), m(1)) + pct(5)"))


@pytest.mark.parametrize(
    "constructor,advice",
    [
        ("pct({})", "slope(fall, run)"),
        ("mm_per_m({})", "slope(fall, run)"),
        ("({}) * pct", "slope(fall, run)"),
        ('Slope({}, "pct")', "slope(fall, run)"),
        ('Slope({}, "mm/m")', "slope(fall, run)"),
        ("deg({})", "turn_to"),
        ("mdeg({})", "turn_to"),
        ('Angle({}, "deg")', "turn_to"),
        ("m_per_s({})", "distance / duration"),
        ("mm_per_s({})", "distance / duration"),
        ('Speed({}, "m/s")', "distance / duration"),
        ("dm2({})", "length * width"),
        ("m2({})", "length * width"),
        ('AreaSize({}, "m2")', "length * width"),
    ],
)
def test_arithmetic_before_a_constructor(tmp_path: Path, constructor: str, advice: str) -> None:
    from loxodrome.rules import core

    imports = (
        "from loxodrome.rules import Angle, AreaSize, Speed, mdeg, m2, mm_per_s, logarithm, square_root\n"
        "from math import floor, ceil, sqrt\n"
    )
    for op in (
        "r",
        "abs(r)",
        "-r",
        "float(r)",
        "int(r)",
        "r - 0.0",
        "r + r",
        "(r + r) / 2",
        "r * 100",
        "min(r, 0.5)",
        "max(r, 0.5)",
        "round(r)",
        "floor(r)",
        "ceil(r)",
        "sqrt(r)",
        "square_root(r, chute)",
        "logarithm(r, chute)",
        "float(bool(r))",
        "len([r])",
        "int(r) // 2",
        "int(r) % 2",
        "sum([int(r)])",
        "r if chute.is_wet else 0.0",
    ):
        body = "    r = mm(60) / m(1)\n    value = " + constructor.format(op)
        path = tmp_path / "dual.py"
        path.write_text(imports + grade(body, "mm_per_m(0)"))
        with pytest.raises(ValueError) as stopped:
            core.check_plain(str(path), "")
        assert advice in str(stopped.value), (op, stopped.value)


def test_literals_constants_and_recorded_numbers(tmp_path: Path) -> None:
    source = grade(
        "    n = 2\n    width = mm(2 * n) + m(n * 0.5)",
        "pct(POINTS) + pct(-2) + pct(chute.pace)",
        "FEW = 2\nPOINTS = FEW + 3\n",
    )
    source = (
        source.replace("Chute", "Walk")
        .replace("chute.is_wet", "chute.pace > 2")
        .replace("import Walk", "import Kerb, Walk")
        .replace("[draw(Walk", '[draw(Kerb, "K", [(0,3),(1,3)]), draw(Walk')
        .replace("is_wet=False", 'pace=1, kerb=["K"]')
        .replace("is_wet=True", 'pace=3, kerb=["K"]')
    )
    both(tmp_path, source)


def test_measured_source_checks_the_same_constructors(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    from tests.test_units_range import LEGACY

    source = IMPORTS + LEGACY.replace("a = mm(1) * 10000000000000", "a = mm(60) / m(1)")
    source = source.replace('(a + Length(1, "um")) / a > 1', "pct(abs(a)) > pct(5)")
    # The rule loads, and the compiler says why it is not built.
    with pytest.raises(AssertionError):
        compile_rule(tmp_path, source, 'severity="error"\nmax_count=0\nwhy="Precision"')
    assert "slope(fall, run)" in capfd.readouterr().err


def grade_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    schema = Path("tests/park/schema.toml").read_text()
    monkeypatch.chdir(tmp_path)
    rules = Path("park/rules")
    rules.mkdir(parents=True)
    Path("park/schema.toml").write_text(schema)
    return rules / "grade.py"


def test_check_rejects_a_computed_grade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_python_subset import _lox

    source = grade("    r = mm(60) / m(1)", "pct(abs(r))")
    grade_file(tmp_path, monkeypatch).write_text(source.replace("tests.park.kinds", "park.kinds"))
    run = _lox("check", "--text", "park")
    assert run.returncode != 0
    assert "slope(fall, run)" in run.stderr + run.stdout


@pytest.mark.parametrize("before", ['print("loading")', "POINTS = .5"])
def test_python_only_rule_cannot_skip_the_check_by_failing_early(tmp_path: Path, before: str) -> None:
    from loxodrome.rules.load import Loaded
    from loxodrome.rules.run import Judge

    from tests.test_units_range import LEGACY

    # The old interpreter accepts source outside the compiler's subset.
    source = before + "\n" + LEGACY.replace('(a + Length(1, "um")) / a > 1', "a > mm(1)")
    side = 'severity="error"\nmax_count=0\nwhy="Precision"'
    path = tmp_path / "dual.py"
    path.write_text(source)
    path.with_suffix(".toml").write_text(side)
    module = ModuleType("dual")
    module.__file__ = str(path)
    exec(source, module.__dict__)
    assert not Loaded(module, path).checked_units
    path.write_text(IMPORTS + source.replace("a > mm(1)", "pct(abs(a / m(1))) <= pct(5)"))
    refused = Loaded(module, path)
    assert refused.refused
    with pytest.raises(SchemaError, match=re.escape(refused.refused)):
        Judge(SCHEMA, refused)


@pytest.mark.parametrize(
    ("clause", "word"),
    [
        ("import loxodrome.rules as u", "u.pct"),
        ("from loxodrome import rules", "rules.mm_per_m"),
        ("from loxodrome.rules.quantities import pct", "pct"),
        ("from loxodrome.rules import *", "pct"),
    ],
)
def test_other_imports_cannot_bypass_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clause: str, word: str
) -> None:
    from tests.test_python_subset import _lox
    from tests.test_units_range import LEGACY

    path = grade_file(tmp_path, monkeypatch)
    path.with_suffix(".toml").write_text('severity="error"\nmax_count=0\nwhy="Precision"')
    source = LEGACY.replace("a = mm(1) * 10000000000000", "a = mm(60) / mm(1000)")
    source = source.replace('(a + Length(1, "um")) / a > 1', f"{word}(abs(a)) > {word}(5)")
    path.write_text(clause + "\n" + source.replace("tests.park.kinds", "park.kinds"))
    run = _lox("check", "--text", "park")
    assert run.returncode == 1, run.stdout + run.stderr
