"""Decisions on invented park surveys in the interpreter and native host."""

import json
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, core, settings
from loxodrome.rules.check import check
from loxodrome.rules.run import Judge, Live, Map

from tests.test_plain_build import SCHEMA, compile_rule

SURVEY = '''
from loxodrome.rules import Example, Fail, Pass, Result, Skip, draw, fails, knows_height, mm, rule
from tests.park.kinds import Chute

@rule("chute.survey", version=1, severity="error")
def survey(chute: Chute) -> Result:
    """Check the survey at the start of a ride."""
    if chute.length() < mm(1000):
        return Skip("short ride")
    known = knows_height(chute, chute.start())
    return Pass() if known else Fail("survey missing", at=chute)


EXAMPLES = [
    Example("Missing", [draw(Chute, "C", [(0, 0), (2, 0)])], fails("C", "survey missing", at=(0, 0))),
    Example("Known", [draw(Chute, "C", geometry=[(0, 0, mm(0)), (2, 0, mm(0))])]),
]
'''

ROWS = {
    "crs": "OGC:CRS84",
    "chute": [
        {"id": "C", "geometry": [[0, 0, None], [20000, 0, None]]},
        {"id": "D", "geometry": [[0, 0, 0], [20000, 0, 0]]},
        {"id": "S", "geometry": [[0, 0, None], [1000, 0, None]]},
    ],
}


def test_format_four_checks_the_whole_declaration_before_judging(tmp_path: Path) -> None:
    _, wasm = compile_rule(tmp_path, SURVEY)
    section = core.rule_section(wasm)
    description = '"text":"Check the survey at the start of a ride."'
    for before, after, field in [
        (description, '"text":"Survey","range":null', "range"),
        (description, '"text":"Survey","horizon":null', "horizon"),
        ('"short ride"', '"          "', "texts"),
    ]:
        changed = section.replace(before, after.ljust(len(before)))
        assert changed != section and len(changed) == len(section)
        with pytest.raises(ValueError, match=field):
            core.open_rule(SCHEMA.layout, changed, "", "")
        with pytest.raises(ValueError, match=field):
            core.WatchRule(SCHEMA.layout, wasm.replace(section.encode(), changed.encode()), [], 1)


def test_survey(tmp_path: Path) -> None:
    rule, wasm = compile_rule(tmp_path, SURVEY)
    assert not check(SCHEMA, rule)
    section = json.loads(core.rule_section(wasm))
    assert "verdict" not in section["rule"] and "limit" not in section["rule"]
    with closing(Map.of_rows(SCHEMA, ROWS)), closing(Judge(SCHEMA, rule)) as judge:
        assert judge.all().skipped is None
        answer = judge.all(record_passes=True, record_skips=True)
    run = core.Kept.capture(SCHEMA.layout, "", "", True, [("survey", wasm, None, "")], json.dumps(ROWS), skips=True)
    report = json.loads(run.output(False)[1])
    assert report["stopped"] == []
    assert (
        report["findings"]
        == answer.findings
        == [
            {
                "key": "chute.survey/C",
                "rule": "chute.survey",
                "version": 1,
                "subjects": ["C"],
                "at": {"lat_ndeg": 0, "lon_ndeg": 0},
                "severity": "error",
                "reason": "survey missing",
                "shown": {},
            }
        ]
    )
    assert report["passed"] == answer.passed == ["chute.survey/D"]
    assert (
        report["skipped"]
        == answer.skipped
        == [{"rule": "chute.survey", "key": "chute.survey/S", "subjects": ["S"], "reason": "short ride"}]
    )
    assert core.Kept(*run.pack()).replay()[0]


@pytest.mark.parametrize("why", ["", '""', "chute.id", '"x"*3', repr("é" * 257), repr("bad\nline")])
def test_literal_failure_reason(tmp_path: Path, why: str) -> None:
    file = tmp_path / "bad.py"
    file.write_text(SURVEY.replace('"survey missing", at=chute', why))
    with pytest.raises(SchemaError, match="reason"):
        settings.read(file)


CROSSINGS = '''
from loxodrome.rules import Done, Example, Fail, Pass, Result, draw, emit, fails, knows_height, meters, mm, near, rule
from tests.park.kinds import Chute, Frame, Slide, crossings

@rule("chute.visits", version=1, severity="warning", reach=meters(1))
def visits(chute: Chute) -> Result:
    """Check the survey at each visit to a frame."""
    for frame in near(Frame, chute, meters(1)):
        for at in crossings(chute, frame):
            emit(frame, lambda: Pass() if knows_height(chute, at) else Fail("survey missing", at=at), along=at)
    return Done()

BEND = draw(Slide, "S", [(1, -1), (1, 0), (1, 1), (3, 1), (3, 0), (3, -1)])
EXAMPLES = [
    Example(
        "Two surveys needed",
        [draw(Chute, "C", [(0, 0), (1, 0), (3, 0), (4, 0)]), BEND],
        fails("C@S#1", "survey missing", at=(1, 0)),
        fails("C@S#2", "survey missing", at=(3, 0)),
    ),
    Example("Even zero is known", [draw(Chute, "C", geometry=[(0, 0, mm(0)), (1, 0, mm(0)), (3, 0, mm(0)), (4, 0, mm(0))]), BEND]),
]
'''


def test_visits(tmp_path: Path) -> None:
    rule, wasm = compile_rule(tmp_path, CROSSINGS)
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]


def test_skip_selection_and_edits(tmp_path: Path) -> None:
    rule, _ = compile_rule(tmp_path, SURVEY)
    with closing(Map.of_rows(SCHEMA, ROWS)) as on, closing(Judge(SCHEMA, rule)) as judge:
        judge.some([2], record_skips=True)
        judge.some([2], record_skips=True)
        with pytest.raises(SchemaError, match="skip recording"):
            judge.some([])
        selected, _ = judge.said()
        assert [s["reason"] for s in selected.skipped or []] == ["short ride"] * 2
        assert judge.all().skipped is None
        live = Live(on, [rule], record_skips=True)
        assert live.outcome().skipped == judge.all(record_skips=True).skipped
        live.change({"crs": "OGC:CRS84", "chute": [{"id": "S", "geometry": [[0, 0, None], [20000, 0, None]]}]})
        assert live.outcome().skipped == []
        assert [f["key"] for f in live.outcome().findings] == ["chute.survey/C", "chute.survey/S"]


def test_reason_is_part_of_each_repeated_answer() -> None:
    from loxodrome.rules.fuzz import compare

    first = {"key": "chute.survey/C", "reason": "survey missing"}
    second = dict(first, reason="survey expired")
    a = compare.findings([first, second], "")
    b = compare.findings([second, first], "")
    assert not compare.differences(a, b, {}, 0, True)
    changed = compare.differences(a, compare.findings([first, first], ""), {}, 1e6, True)
    assert compare.allowed(changed) and changed[0]["key"] == first["key"]
    assert ["fail", "survey expired"] in changed[0]["actual"]
    with pytest.raises(SchemaError):
        compare.findings([dict(first, measured=0)], "")


def test_decision_commands(tmp_path: Path) -> None:
    from loxodrome.rules.report import read_snapshot

    from tests.test_plain_review import project
    from tests.test_settings_decorator import PARK, command

    source = project(tmp_path) / "chute_survey.py"
    source.write_text(SURVEY)
    (tmp_path / "map.json").write_text(json.dumps(ROWS))
    inputs = (PARK, "--map", "map.json")
    text = command(tmp_path, "--text", "judge", *inputs, "--record-skips", "--keep", "survey.lox", status=4)
    assert "latitude 0.000000000°: survey missing" in text and "skipped: chute.survey/S: short ride" in text
    assert "null" not in text and "limit" not in text
    assert "Same answer" in command(tmp_path, "--text", "replay", "survey.lox")
    for owner, message in [("C", "survey missing"), ("D", "Pass"), ("S", "short ride")]:
        text = command(tmp_path, "--text", "explain", "chute.survey/" + owner, "survey.lox")
        assert message in text and "delta" not in text
    command(tmp_path, "--text", "report", "survey.lox", "--out", "sheet.html", status=4)
    saved = read_snapshot(tmp_path / "sheet.html")["run"]
    assert saved["skipped"][0]["reason"] == "short ride"
    assert saved["findings"][0]["reason"] == "survey missing"
    assert "survey missing" in command(tmp_path, "--text", "find", PARK, "--words", "survey missing")
    assert "fails: C: survey missing" in command(
        tmp_path, "--text", "try", source.relative_to(tmp_path), "--map", "map.json"
    )


@pytest.mark.parametrize("answer", ["Pass()", 'Skip("short ride")', 'Gap("cannot_measure", frame)'])
def test_two_stations(tmp_path: Path, answer: str) -> None:
    rows = json.loads(Path("tests/park/say-more.json").read_text())
    rows["chute"] = [{"id": "C", "geometry": [[100000, 0, 0], [120000, 0, 0], [140000, 0, None]]}]
    rows["slide"][0]["id"] = "S"
    source = CROSSINGS.replace("Pass, Result", "Pass, Skip, Gap, Result").replace(
        "Pass() if knows", answer + " if knows"
    )
    # Draw vertices at both crossings so each expected gap has a stable station key.
    if answer.startswith("Gap"):
        source = source.replace("Pass, Skip, Gap,", "Pass, Skip, Gap, no_verdict,").replace(
            "mm(0))]), BEND]),",
            'mm(0))]), BEND], no_verdict("C@S#1", "cannot_measure"), no_verdict("C@S#2", "cannot_measure")),',
        )
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        result = judge.all(record_passes=True, record_skips=True)
    run = core.Kept.capture(SCHEMA.layout, "", "", True, [("visits", wasm, None, "")], json.dumps(rows), skips=True)
    report = json.loads(run.output(False)[1])
    assert not report["stopped"]
    assert report["findings"] == result.findings
    [failure] = result.findings
    assert failure["key"] == "chute.visits/C@S#1:130000:0" and failure["reason"] == "survey missing"
    assert report["passed"] == result.passed
    assert report["skipped"] == result.skipped
    assert report["gaps"] == result.gaps
    first = "chute.visits/C@S#0:110000:0"
    if answer.startswith("Pass"):
        assert result.passed == [first]
    else:
        entry = report["skipped" if answer.startswith("Skip") else "gaps"][0]
        assert entry["key"] == first and entry["reason"] in answer
    assert run.replay()[0]


@pytest.mark.parametrize("answer", ["Skip()", 'Skip("")', "Skip(chute.id)", "Gap(chute.id, chute)"])
def test_skip_and_gap_need_literal_text(tmp_path: Path, answer: str) -> None:
    file = tmp_path / "bad.py"
    file.write_text(SURVEY.replace('Skip("short ride")', answer))
    with pytest.raises(SchemaError, match="reason"):
        settings.read(file)


@pytest.mark.parametrize("end", ['Skip("late")', 'Fail("late")', "Pass()"])
def test_cannot_return_another_answer_after_emit(tmp_path: Path, end: str) -> None:
    source = CROSSINGS.replace("return Done()", f"return {end}")
    file = tmp_path / "visits.py"
    file.write_text(source)
    with pytest.raises(SchemaError, match=r"emit.*write return Done\(\)"):
        settings.read(file)


def test_bare_return_finishes_emissions(tmp_path: Path) -> None:
    rule, wasm = compile_rule(tmp_path, CROSSINGS.replace("return Done()", "return"))
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]


def test_lox_check_finds_the_emitting_rule_after_a_decorated_helper(tmp_path: Path) -> None:
    from tests.test_plain_review import project
    from tests.test_settings_decorator import PARK, command

    source = project(tmp_path) / "chute_visits.py"
    helper = """from functools import cache


@cache
def label() -> str:
    \"\"\"Name the park.\"\"\"
    return "park"


"""
    source.write_text(CROSSINGS.replace("@rule(", helper + "@rule(").replace("return Done()", "return"))
    assert "chute.visits" in command(tmp_path, "--text", "check", PARK)


def test_return_a_decision_helper(tmp_path: Path) -> None:
    source = SURVEY.replace(
        "    known =", "    return decide(chute)\n\ndef decide(chute: Chute) -> Result:\n    known ="
    )
    source = source.replace('Fail("survey missing", at=chute)', 'Fail("survey missing", at=chute, reason=chute.end())')
    source = source.replace(
        'fails("C", "survey missing", at=(0, 0))', 'fails("C", "survey missing", at=(0, 0), reason=(2, 0))'
    )
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]
    file = tmp_path / "bad.py"
    file.write_text(source.replace("def decide(chute: Chute) -> Result", "def decide(chute: Chute) -> bool"))
    with pytest.raises(SchemaError, match="write -> Result on decide"):
        settings.read(file)


@pytest.mark.parametrize("why", ["\u200b", " \u200d\ufeff ", "\u2060\u200e\u200f", "\ufe0f"])
@pytest.mark.parametrize("message", ["survey missing", "short ride"])
def test_reasons_must_be_visible(tmp_path: Path, why: str, message: str) -> None:
    file = tmp_path / "bad.py"
    file.write_text(SURVEY.replace(message, why))
    with pytest.raises(SchemaError, match="visible literal reason"):
        settings.read(file)


@pytest.mark.parametrize("emitting", [True, False])
@pytest.mark.parametrize("record", [True, False])
def test_a_skipped_call_is_unmeasured(tmp_path: Path, emitting: bool, record: bool) -> None:
    source = SURVEY
    if emitting:
        source = (
            source.replace("import Example", "import Done, emit, Example")
            .replace('return Skip("short ride")', 'emit(chute, lambda: Skip("short ride"))\n        return Done()')
            .replace(
                'return Pass() if known else Fail("survey missing", at=chute)',
                'emit(chute, lambda: Pass() if known else Fail("survey missing", at=chute))\n    return Done()',
            )
            .replace('fails("C",', 'fails("C@C",')
        )
    _, wasm = compile_rule(tmp_path, source)
    for rows, empty in [(ROWS["chute"][-1:], True), (ROWS["chute"], False)]:
        run = core.Kept.capture(
            SCHEMA.layout, "", "", False, [("survey", wasm, None, "")], json.dumps(dict(ROWS, chute=rows)), skips=record
        )
        assert run.unmeasured == (["chute.survey"] if empty else [])
        assert not json.loads(run.output(False)[1])["stopped"]


def test_find_indexes_a_numeric_skip(tmp_path: Path) -> None:
    from tests.test_plain_build import DUAL
    from tests.test_plain_review import project
    from tests.test_settings_decorator import PARK, command

    rule = project(tmp_path) / "chute_dual.py"
    rule.write_text(DUAL.replace('Skip("step")', 'Skip("winter closure")'))
    assert "winter closure" in command(tmp_path, "--text", "find", PARK, "--words", "winter closure")


def test_changed_skip_in_fuzz_text(capsys: pytest.CaptureFixture[str]) -> None:
    from loxodrome.rules.fuzz import _print

    def skipped(why: str) -> dict[str, object]:
        return {"skipped": [{"key": "chute.survey/C", "reason": why}]}

    _print(
        dict(
            rule="chute.survey",
            seed=0,
            cases=1,
            checks={"order": 1},
            faulty=False,
            untried=[],
            skipped=[],
            intended=[],
            advice=[],
            exceptions=dict(total=0, missing=[]),
            branches=dict(total=0, missing=[]),
            literals={"unavailable": "test"},
            failure=dict(
                minimal=True,
                index=0,
                check="order",
                example="",
                actual=skipped("closed"),
                expected=skipped("short ride"),
            ),
        )
    )
    text = capsys.readouterr().out
    assert "closed" in text and "short ride" in text


def with_helper(body: str, answer: str) -> str:
    return f'''
from loxodrome.rules import Done, Example, Fail, Gap, Pass, Result, draw, emit, fails, no_verdict, rule
from tests.park.kinds import Chute

def decide(c: Chute) -> Result:
    return {answer}

@rule("chute.survey", version=1, severity="error")
def survey(c: Chute) -> Result:
    """Check the survey at the start of a ride."""
    {body}
'''


@pytest.mark.parametrize("answer", ['Fail("wet")', 'Gap("cannot_measure", c)'])
@pytest.mark.parametrize("use", ["decide(c)", "lost = decide(c)", "emit(c, decide(c))"])
def test_lox_check_requires_an_answer_from_a_helper(tmp_path: Path, use: str, answer: str) -> None:
    from tests.test_plain_review import project
    from tests.test_settings_decorator import PARK, command

    file = project(tmp_path) / "chute_survey.py"
    body = f"if c.is_wet:\n        {use}\n    return Pass()"
    if use.startswith("emit"):
        body = f"{use}\n    emit(c, Pass())\n    return Done()"
    file.write_text(with_helper(body, answer))
    assert "emit(other, lambda: decide(…))" in command(tmp_path, "--text", "check", PARK, status=1)


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029"])
@pytest.mark.parametrize("message", ["survey missing", "short ride"])
def test_one_line_reason(tmp_path: Path, separator: str, message: str) -> None:
    reason = f"dry{separator}second line"
    file = tmp_path / "bad.py"
    file.write_text(SURVEY.replace(message, reason))
    with pytest.raises(SchemaError, match="visible literal reason"):
        settings.read(file)
    assert not core.valid_reason(reason)


@pytest.mark.parametrize("reason", ["\u200b", "dry\u2028wet", "dry\u2029wet", "\ud800"])
def test_fuzz_requires_the_same_one_line_reasons(reason: str) -> None:
    from loxodrome.rules.fuzz.compare import allowed, findings

    key = "chute.survey/C"
    with pytest.raises(SchemaError, match="reason"):
        findings([{"key": key, "reason": reason}], "mm")
    with pytest.raises(SchemaError, match="reported difference"):
        allowed([{"key": key, "actual": [["skip", reason]], "expected": []}])


def test_lambda_keeps_the_helper_gap_on_the_emission(tmp_path: Path) -> None:
    source = with_helper(
        "emit(c, lambda: decide(c))\n    return Done()", 'Gap("cannot_measure", c) if c.is_wet else Fail("dry")'
    )
    source += """
EXAMPLES = [
    Example("Wet", [draw(Chute, "C", [(0, 0), (1, 0)], is_wet=True)], no_verdict("C@C", "cannot_measure")),
    Example("Dry", [draw(Chute, "C", [(0, 0), (1, 0)], is_wet=False)], fails("C@C", "dry", at=(0, 0))),
]
"""
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]
