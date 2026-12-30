"""The neighbours of one layer can discover the next in any order."""

import json
import signal
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import reachable
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.limit import within
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from tests.park.kinds import Walk
from tests.test_order import PROBE, SCHEMA, joined, probe


def network() -> dict[str, Any]:
    links = {"A": "CCBA", "B": "ZZA", "C": "YZ", "Y": "X", "Z": "X", "X": "A", "D": ""}
    return dict(
        crs="OGC:CRS84",
        walk=[
            dict(id=t, geometry=[[i * 1000, 0], [i * 1000, 500]], kerb=["K"], beside=list(ids))
            for i, (t, ids) in enumerate(links.items())
        ],
    )


@pytest.mark.parametrize("limit", ["", ", steps=3", ", 2"])
def test_layers_cycles_and_step_limit(tmp_path: Path, limit: str) -> None:
    code = PROBE.replace("in_order", "reachable").format(expression=f"reachable(walk, lambda w: w.beside{limit})")
    rule, worker = probe(tmp_path, code)
    rows = network()
    for _ in range(2):
        with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
            answer = judge.all(record_passes=True).sorted()
        report = joined(worker, rows)
        assert report["findings"] == answer.findings
        assert report["gaps"] == answer.gaps
        assert report["passed"] == answer.passed
        if limit == ", 2":
            assert [(g["reason"], g["about"]) for g in answer.gaps if g["key"] == "walk.probe/A"] == [
                ("cannot_measure", "Y")
            ]
        else:
            first = next(f for f in answer.findings if f["key"] == "walk.probe/A")
            assert first["subjects"] == list("ABCYZX")
            assert first["measured"] == 5
        rows["walk"].reverse()
        for row in rows["walk"]:
            row["beside"].reverse()


def test_no_result_when_worker_lacks_a_row(tmp_path: Path) -> None:
    code = PROBE.replace("in_order", "reachable").format(expression="reachable(walk, lambda w: w.beside)")
    _, worker = probe(tmp_path, code)
    cut = worker.cut(json.dumps(network()), [[0, 1500], []])
    reports = [
        worker.work(p, [r for r in data if json.loads(r)[1]["id"] != "X"])
        for p, data in zip(cut["plan"]["pieces"], cut["rows"], strict=True)
    ]
    report = worker.join(cut["plan"], reports)["report"]
    assert "walk.probe/A" not in report["passed"] and not report["findings"]
    assert [g["reason"] for g in report["gaps"] if g["key"] == "walk.probe/A"] == ["missing_rows"]


@pytest.mark.parametrize("limit", [0, -1])
def test_only_the_start(tmp_path: Path, limit: int) -> None:
    code = PROBE.replace("in_order", "reachable").replace(
        'draw(Walk, "A", [(0, 0), (1, 0)],', 'draw(Walk, "A", [(0, 0), (1, 0)], pace=1,'
    )
    code = code.format(expression="reachable(walk, lambda w: w.beside, steps=walk.pace)")
    rule, worker = probe(tmp_path, code)
    rows = network()
    for walk in rows["walk"]:
        walk["pace"] = limit
    rows["walk"][-1]["beside"] = ["D", "D"]
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        answer = judge.all(record_passes=True).sorted()
    report = joined(worker, rows)
    assert report["gaps"] == answer.gaps
    assert report["passed"] == answer.passed == (["walk.probe/D"] if limit == 0 else [])
    assert len(answer.gaps) == len(rows["walk"]) - len(report["passed"])
    assert all(gap["reason"] == "cannot_measure" for gap in answer.gaps)


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="No alarm on this system")
def test_timeout_during_reachable_identifies_repeated_searches() -> None:
    def neighbours(walk: Walk) -> list[Walk]:
        signal.raise_signal(signal.SIGALRM)
        return []

    rule = Use(Path("tests/park")).rule("walk.sideways")
    with pytest.raises(SchemaError, match="reachable.*starts.*component"), within(60, rule):
        reachable(Walk(0), neighbours)
