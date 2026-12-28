"""Run the park checks whole in Python and in pieces with compiled rules."""

import json
from collections import Counter
from contextlib import closing
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Owners, Pieces
from loxodrome.rules.run import Judge, Map, Outcome

Row = dict[str, Any]
Answers = Counter[tuple[str, str]]


def module(use: Use, name: str, folder: Path) -> bytes:
    rule = use.rule(name)
    said = folder / f"{name}.json"
    said.write_text(rule.said(use.schema))
    wasm = folder / f"{name}.wasm"
    assert core.command("compile", [str(rule.file), str(said), str(wasm), str(rule.times)]) == 0
    return wasm.read_bytes()


def _answers(passed: list[str], findings: list[Row], gaps: list[Row]) -> Answers:
    counts = Counter(("pass", key) for key in passed)
    counts.update(("fail", f["key"]) for f in findings if not f["rule"].startswith("schema."))
    counts.update(("gap", g["key"]) for g in gaps)
    return counts


def compare(
    use: Use, judges: list[Judge], worker: Pieces, rows: Row, expected: Answers, owners: Owners | None = None
) -> list[Row]:
    with closing(Map.of_rows(use.schema, rows)) as on:
        whole = Outcome()
        whole.findings.extend(on.findings)
        for judge in judges:
            whole.add(judge.all(record_passes=True))
        whole.sorted()
    actual = _answers(whole.passed or [], whole.findings, whole.gaps)
    assert actual == expected, (rows, actual - expected, expected - actual)
    cut = worker.cut(json.dumps(rows), [[0], [0]], owners=owners)
    replies = [worker.work(p, data) for p, data in zip(cut["plan"]["pieces"], cut["rows"])]
    joined = worker.join(cut["plan"], reversed(replies))
    report = joined["report"]
    assert not report["stopped"]
    assert report["passed"] == whole.passed, rows
    assert report.get("pass_readings", []) == whole.pass_readings, rows
    assert report["findings"] == whole.findings, rows
    assert report["gaps"] == whole.gaps, rows
    jobs: list[Row] = joined["jobs"]
    return jobs
