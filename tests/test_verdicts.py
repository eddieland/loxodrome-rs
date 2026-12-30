"""Decisions on invented park surveys in the interpreter and native host."""

import json
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, core, settings
from loxodrome.rules.check import check
from loxodrome.rules.run import Judge, Map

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


def test_survey(tmp_path: Path) -> None:
    rule, wasm = compile_rule(tmp_path, SURVEY)
    assert not check(SCHEMA, rule)
    section = json.loads(core.rule_section(wasm))
    assert section["rule"]["verdict"] == "decision" and "limit" not in section["rule"]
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
    Example("Even zero is known", [draw(Chute, "C", geometry=[(0, 0, mm(0)), (4, 0, mm(0))]), BEND]),
]
'''


def test_visits(tmp_path: Path) -> None:
    rule, wasm = compile_rule(tmp_path, CROSSINGS)
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]
