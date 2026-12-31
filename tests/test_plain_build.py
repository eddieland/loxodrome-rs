"""Check the original source and its format 4 module against the same examples."""

import json
import re
from pathlib import Path
from types import ModuleType

import pytest
from loxodrome.rules import SchemaError, core, settings
from loxodrome.rules.check import check
from loxodrome.rules.load import Loaded, Use

from tests.test_plain_checks import WRONG

SCHEMA = Use(Path("tests/park")).schema
SOURCE = '''
from loxodrome.rules import (
    AtMost, Above, Example, Height, Length, Result, check, draw, fails, height_at, limit, mm, rule,
    above, at_most, setting, Skip, no_verdict,
)
from tests.park.kinds import Chute

@rule("chute.dual", version=1, severity="error")
def dual(
    chute: Chute,
    top_mm: AtMost[Height] = limit(mm(2000), round_to=mm(1), range=(mm(1500), mm(2500)), why="platform"),
    bottom_mm: Above[Height] = limit(mm(0), exact=True, range=(mm(-1), mm(150)), why="off the ground"),
    run_mm: Length = setting(mm(500), range=(mm(300), mm(700)), why="skip steps"),
) -> Result:
    """Check the start and end heights."""
    if chute.length() < run_mm:
        return Skip("step")
    return check(PAIRS)

EXAMPLES = [
    Example("top wins", [draw(Chute, "A", geometry=[(0, 0, mm(2001)), (2, 0, mm(0))])],
            fails("A", mm(2001), at=(0, 0)).breaking("top_mm")),
    Example("on the ground", [draw(Chute, "A", geometry=[(0, 0, mm(2000)), (2, 0, mm(0))])],
            fails("A", mm(0), at=(0, 0)).breaking("bottom_mm")),
    Example("both pass", [draw(Chute, "A", geometry=[(0, 0, mm(2000)), (2, 0, mm(1))])]),
    Example("unknown", [draw(Chute, "A", [(0, 0), (1, 0)])], no_verdict("A", "missing_height")),
    Example("one step", [draw(Chute, "A", [(0, 0), (0.2, 0)])]),
]
'''
TOP = "height_at(chute, chute.start())"
BOTTOM = "height_at(chute, chute.end())"


def compile_rule(tmp_path: Path, source: str, side: str | None = None) -> tuple[Loaded, bytes]:
    file = tmp_path / "dual.py"
    file.write_text(source)
    if side is not None:
        file.with_suffix(".toml").write_text(side)
    author = settings.read(file)
    module = ModuleType("dual")
    module.__file__ = str(file)
    exec(compile(source, str(file), "exec", dont_inherit=True), module.__dict__)
    rule = Loaded(module, file, author)
    said, wasm = tmp_path / "dual.json", tmp_path / "dual.wasm"
    said.write_text(rule.said(SCHEMA))
    assert core.command("compile", [str(file), str(said), str(wasm)]) == 0
    return rule, wasm.read_bytes()


@pytest.mark.parametrize(
    "pairs",
    [
        f"{TOP} <= top_mm, {BOTTOM} > bottom_mm",
        f"bottom_mm < {BOTTOM}, top_mm >= {TOP}",
        f"above({BOTTOM}, bottom_mm), at_most({TOP}, top_mm)",
    ],
)
def test_both_endpoints(tmp_path: Path, pairs: str) -> None:
    rule, wasm = compile_rule(tmp_path, SOURCE.replace("PAIRS", pairs))
    assert not check(SCHEMA, rule)
    section = core.rule_section(wasm)
    assert json.loads(section)["format"] == 4
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, section) == [(e.name, []) for e in rule.examples]


@pytest.mark.parametrize("wrong", WRONG, ids=lambda path: path.stem)
def test_failure_before_import(tmp_path: Path, wrong: Path) -> None:
    file = tmp_path / "bad.py"
    source = wrong.read_text()
    file.write_text(source + '\nraise RuntimeError("never execute this rule")\n')
    if side := re.search(r"^# beside it, a .toml file with: (.*)$", source, re.M):
        file.with_suffix(".toml").write_text("" if side[1] == "nothing" else side[1])
    expected = re.search(r"^# line (\d+): (.*)$", source, re.M)
    with pytest.raises(SchemaError) as caught:
        settings.read(file)
    assert expected and str(caught.value) == f"{file}:{expected[1]}: {expected[2]}"


DUAL = SOURCE.replace("PAIRS", f"{TOP} <= top_mm, {BOTTOM} > bottom_mm")
PROFILE = '["chute.dual"]\nversion=1\nwhy="refit"\n'


def test_rounding_steps_survive_the_profile_and_replay(tmp_path: Path) -> None:
    from contextlib import closing

    from loxodrome.rules.run import Judge, Map

    source = (
        DUAL.replace("round_to=mm(1)", "round_to=mm(5)")
        .replace("exact=True", "round_to=mm(10)")
        .replace("mm(-1)", "mm(-10)")
        .replace("mm(2001)", "mm(2005)")
        .replace("mm(1)", "mm(10)")
    )
    rule, wasm = compile_rule(tmp_path, source)
    section = core.rule_section(wasm)
    declared = json.loads(section)["rule"]
    assert declared["limit"]["round_to"] == {"count": 5, "unit": "mm", "ties": "away_from_zero"}
    assert declared["numbers"][0]["round_to"] == {"count": 10, "unit": "mm", "ties": "away_from_zero"}
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, section) == [(e.name, []) for e in rule.examples]
    for setting in ("top_mm=2001", "bottom_mm=11", "except=[{where={staffed=true},top_mm=2001}]"):
        with pytest.raises(ValueError, match="multiple"):
            host.lay(SCHEMA.layout, "", PROFILE + setting)
    rows = {
        "crs": "OGC:CRS84",
        "chute": [
            {"id": "A", "geometry": [[0, 0, 2007], [20000, 0, 5]]},
            {"id": "B", "geometry": [[0, 0, 2008], [20000, 0, 5]]},
            {"id": "C", "geometry": [[0, 0, 2000], [20000, 0, -5]]},
        ],
    }
    profile = PROFILE + "top_mm=2005"
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule, profile)) as judge:
        answer = judge.all(record_passes=True)
    run = core.Kept.capture(SCHEMA.layout, profile, "", True, [("dual", wasm, None, "")], json.dumps(rows))
    report = json.loads(run.output(False)[1])
    assert report["passed"] == answer.passed == ["chute.dual/A"]
    assert report["findings"] == answer.findings
    assert [f["measured"] for f in report["findings"]] == [2010, -10]
    assert [f["limit"]["round_to"] for f in report["findings"]] == [5, 10]
    assert report["pass_readings"] == answer.pass_readings
    readings = report["pass_readings"][0]["readings"]
    assert [(r["measured"], r["round_to"]) for r in readings] == [(2005, 5), (10, 10)]
    assert core.Kept(*run.pack()).replay()[0]


def test_settings_reach_the_profile_and_the_host(tmp_path: Path) -> None:
    from loxodrome.rules.run import Judge

    source = DUAL.replace(" AtMost,", " When, AtMost,").replace(
        'severity="error"',
        'severity="error", trial=True, exceptions=[When({"staffed": True}, limits={"top_mm": mm(2400)})]',
    )
    rule, wasm = compile_rule(tmp_path, source)
    section = json.loads(core.rule_section(wasm))["rule"]
    assert section["exceptions"] and section["trial"]
    profile = PROFILE + "top_mm=2100\nrun_mm=600\nbottom_mm=12"
    judge = Judge(SCHEMA, rule, profile)
    try:
        assert judge.trial
        host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
        assert host.lay(SCHEMA.layout, "", profile)
        for setting in ("top_mm=2501", "top_mm=2000.5", "exit_mm=10", "run_mm=701"):
            with pytest.raises(ValueError) as host_error:
                host.lay(SCHEMA.layout, "", PROFILE + setting)
            with pytest.raises(SchemaError) as interpreted:
                judge.lay(profile=PROFILE + setting)
            assert setting.partition("=")[0] in str(interpreted.value)
            assert str(interpreted.value) == str(host_error.value)
        judge.lay()
    finally:
        judge.close()


def test_numbers_beside_the_rule(tmp_path: Path) -> None:
    from loxodrome.rules.run import Judge

    source = DUAL.replace(', severity="error"', "")
    for name, value in [
        ("top_mm", "limit(round_to=mm(1))"),
        ("bottom_mm", "limit(exact=True)"),
        ("run_mm", "setting()"),
    ]:
        source = re.sub(rf"({name}: .*? = ).*", rf"\g<1>{value},", source)
    side = """severity = "error"
top_mm = "passage_mm"
[numbers]
bottom_mm = {value=0, range=[-1,150], why="off the ground"}
run_mm = {value=500, range=[300,700], why="skip steps"}
"""
    rule, wasm = compile_rule(tmp_path, source, side)
    section = json.loads(core.rule_section(wasm))["rule"]
    assert section["limit"]["shared"] == "passage_mm"
    assert section["limit"]["value"]["count"] == 1500
    profile = '[shared]\nversion=2\nwhy="Refit"\npassage_mm=1800'
    judge = Judge(SCHEMA, rule, profile)
    judge.close()
    core.WatchRule(SCHEMA.layout, wasm, [], 1).lay(SCHEMA.layout, "", profile)
    with pytest.raises(SchemaError, match="top_mm has no number"):
        compile_rule(tmp_path, source, "# comment only")
    with pytest.raises(SchemaError, match="Keep the numbers in one place"):
        compile_rule(tmp_path, DUAL, side)


@pytest.mark.parametrize(
    ("option", "message"),
    [
        ("", "say how it compares"),
        ("exact=False, ", "say how it compares"),
        ("exact=True, round_to=mm(1), ", "say how it compares"),
        ("round_to=mm(0), ", "takes a step with a unit"),
        ("round_to=mm(7), ", "no multiple of its step"),
        ("round_to=mm(1.00000000000000001), ", "loses precision"),
        ("round_to=mm(1e-16), ", "denominator"),
        ("round_to=mm(1e400), ", "numerator"),
        ("round_to=mm(0.3), ", "no multiple of its step"),
        ("round_to=meters(1), ", "quantity and unit of the limit"),
    ],
)
def test_no_implicit_or_approximate_step(tmp_path: Path, option: str, message: str) -> None:
    file = tmp_path / "dual.py"
    file.write_text(DUAL.replace("round_to=mm(1), ", option))
    with pytest.raises(SchemaError, match=message):
        settings.read(file)


WEIGHT = '''
from loxodrome.rules import AtLeast, Example, Result, When, check, draw, fails, limit, rule
from tests.park.kinds import Net, Weight

@rule("net.load", version=1, severity="error",
      exceptions=[When({"age_group":"toddlers"}, limits={"min_weight_kg": Weight(50, "kg")})])
def load(
    net: Net,
    min_weight_kg: AtLeast[Weight] = limit(
        Weight(200, "kg"), PRECISION, range=(Weight(50, "kg"), Weight(300, "kg")), why="Proof load"
    ),
) -> Result:
    """A net was tested with enough."""
    return check(net.tested_with >= min_weight_kg)

EXAMPLES = [
    Example("edge", [draw(Net, "N", [(0, 0),(4,0)], age_group="all", tested_with=Weight(200, "kg"))]),
    Example("low", [draw(Net, "N", [(0, 0),(4,0)], age_group="all", tested_with=Weight(199, "kg"))],
            fails("N", Weight(199, "kg"), at=(0,0))),
    Example("half", [draw(Net, "N", [(0, 0),(4,0)], age_group="all", tested_with=Weight(199500, "g"))]HALF),
    Example("small", [draw(Net, "N", [(0, 0),(4,0)], age_group="toddlers", tested_with=Weight(50, "kg"))]),
]
'''


@pytest.mark.parametrize("exact", [False, True])
def test_half_a_unit_on_a_schema_quantity(tmp_path: Path, exact: bool) -> None:
    precision = "exact=True" if exact else 'round_to=Weight(1, "kg")'
    half = ', fails("N", Weight(199500, "g"), at=(0,0))' if exact else ""
    rule, wasm = compile_rule(tmp_path, WEIGHT.replace("PRECISION", precision).replace("HALF", half))
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("name", ["post_load", "chute_band", "chute_run", "post_tether"])
def test_legacy_declarations_keep_their_examples(tmp_path: Path, name: str) -> None:
    file = Path("tests/park/rules") / (name + ".py")
    rule, wasm = compile_rule(tmp_path, file.read_text(), file.with_suffix(".toml").read_text())
    assert not rule.rule.plain
    assert not check(SCHEMA, rule)
    section = core.rule_section(wasm)
    assert json.loads(section)["format"] == 4
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, section) == [(e.name, []) for e in rule.examples]


def test_checked_source_matches_the_loaded_function(tmp_path: Path) -> None:
    file = tmp_path / "dual.py"
    file.write_text(DUAL)
    module = ModuleType("dual")
    module.__file__ = str(file)
    exec(compile(DUAL, str(file), "exec", dont_inherit=True), module.__dict__)
    file.write_text(DUAL.replace("2000", "2100"))
    with pytest.raises(SchemaError, match="source changed after import"):
        Loaded(module, file, settings.read(file))


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ('Skip("")', "Skip needs its reason"),
        ("Fail()", "Fail needs its reason"),
        ('Fail("survey missing")', "a rule with limits must return check"),
        ("Pass()", "a rule with limits must return check"),
    ],
)
def test_unsupported_answers_are_never_silent(tmp_path: Path, answer: str, error: str) -> None:
    file = tmp_path / "dual.py"
    file.write_text(DUAL.replace('Skip("step")', answer))
    with pytest.raises(SchemaError, match=error):
        settings.read(file)


@pytest.mark.parametrize("case", ["apron", "decision", "skip", "step"])
def test_format_three_declaration(tmp_path: Path, case: str) -> None:
    from tests.test_verdicts import CROSSINGS

    source = {
        "apron": Path("tests/plain/rules/post_apron.py").read_text(),
        "decision": CROSSINGS,
        "skip": Path("tests/plain/rules/post_load.py")
        .read_text()
        .replace("    Result,", "    Result, Skip,")
        .replace("    return check(", '    if count == 0:\n        return Skip("no frames")\n    return check('),
        "step": DUAL.replace('    if chute.length() < run_mm:\n        return Skip("step")', "    run = run_mm"),
    }[case]
    compile_rule(tmp_path, source)
    file, said, wasm = (tmp_path / f"dual.{ext}" for ext in ("py", "json", "wasm"))
    section = json.loads(said.read_text())
    section["format"] = 3
    said.write_text(json.dumps(section))
    assert core.command("compile", [str(file), str(said), str(wasm)]) == 0
    data = wasm.read_bytes()
    assert json.loads(core.rule_section(data))["format"] == (3 if case == "apron" else 4)
    assert (b"emit_decided" in data) == (case == "decision")
    core.WatchRule(SCHEMA.layout, data, [], 1)


def test_fractional_steps_in_both_limits_and_replay(tmp_path: Path) -> None:
    from contextlib import closing

    from loxodrome.rules.run import Judge, Map

    source = (
        DUAL.replace("round_to=mm(1)", "round_to=mm(0.5)")
        .replace("exact=True", "round_to=mm(0.1)")
        .replace("[Height]", "[Length]")
        .replace(TOP, f"{TOP}.above_datum() / 4")
        .replace(BOTTOM, f"{BOTTOM}.above_datum() / 20")
        .replace("mm(2000)),", "mm(8000)),")
        .replace("mm(2001)),", "mm(8001)),")
        .replace('fails("A", mm(2001)', 'fails("A", mm(2000.5)')
    )
    rule, wasm = compile_rule(tmp_path, source)
    section = core.rule_section(wasm)
    declared = json.loads(section)["rule"]
    assert declared["limit"]["round_to"] == {"count": 1, "denominator": 2, "unit": "mm", "ties": "away_from_zero"}
    assert declared["numbers"][0]["round_to"]["denominator"] == 10
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    assert host.check(SCHEMA.layout, section) == [(e.name, []) for e in rule.examples]
    rows = {
        "crs": "OGC:CRS84",
        "chute": [
            {"id": "A", "geometry": [[0, 0, 8001], [20000, 0, 0]]},
            {"id": "B", "geometry": [[0, 0, 8000], [20000, 0, -1]]},
            {"id": "C", "geometry": [[0, 0, 8000], [20000, 0, 1]]},
        ],
    }
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule, "")) as judge:
        answer = judge.all(record_passes=True)
    run = core.Kept.capture(SCHEMA.layout, "", "", True, [("dual", wasm, None, "")], json.dumps(rows))
    report = json.loads(run.output(False)[1])
    assert report["findings"] == answer.findings
    assert [f["measured"] for f in report["findings"]] == [2000.5, -0.1]
    assert [f["limit"]["round_to"] for f in report["findings"]] == [0.5, 0.1]
    assert report["pass_readings"] == answer.pass_readings
    assert report["pass_readings"][0]["readings"][1]["measured"] == 0.1
    assert core.Kept(*run.pack()).replay()[0]
