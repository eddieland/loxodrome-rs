"""Exercise a whole returned list in the interpreter and a compiled worker."""

import json
from contextlib import closing
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

SCHEMA = Use(Path("tests/park")).schema
PROBE = '''
from loxodrome.rules import AtMost, Example, Measured, draw, fails, in_order, rule
from tests.park.kinds import Walk

@rule("walk.probe", version=1, limit=AtMost("max_count"))
def probe(walk: Walk) -> Measured:
    """Check the result in order."""
    links = walk.beside
    result = {expression}
    for one in result:
        one.name_in_finding()
    if links and links[0] != walk.beside[0]:
        return Measured(-1)
    return Measured(len(result))

EXAMPLES = [
    Example("Two", [draw(Walk, "A", [(0, 0), (1, 0)], beside=["C", "B"]),
                    draw(Walk, "B", [(0, 1), (1, 1)], beside=[], pace=1),
                    draw(Walk, "C", [(0, 2), (1, 2)], beside=[], pace=2)], fails("A", 2, at=(0, 0))),
    Example("One", [draw(Walk, "A", [(0, 0), (1, 0)], beside=["B"]),
                    draw(Walk, "B", [(0, 1), (1, 1)], beside=[], pace=1)]),
]
'''


def probe(folder: Path, code: str) -> tuple[Loaded, Pieces]:
    path = folder / "probe.py"
    path.write_text(code)
    module = ModuleType("probe")
    module.__file__ = str(path)
    exec(compile(code, str(path), "exec", dont_inherit=True), module.__dict__)
    rule = Loaded(module, path)
    rule.settings = 'severity="error"\nmax_count=1\nwhy="One neighbour"'
    said, wasm = folder / "said.json", folder / "probe.wasm"
    said.write_text(rule.said(SCHEMA))
    assert core.command("compile", [str(path), str(said), str(wasm)]) == 0
    return rule, Pieces(SCHEMA.layout, [wasm.read_bytes()], "", record_passes=True)


def joined(worker: Pieces, rows: dict[str, Any]) -> dict[str, Any]:
    cut = worker.cut(json.dumps(rows), [[0], []])
    reports = [worker.work(p, data) for p, data in zip(cut["plan"]["pieces"], cut["rows"], strict=True)]
    result: dict[str, Any] = worker.join(cut["plan"], reports)["report"]
    assert not result["stopped"]
    return result


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("in_order(links)", "BBCé\ue000🦆🦆"),
        ("in_order(links, key=lambda w: -w.pace)", "Cé🦆🦆BB\ue000"),
        ("in_order(links, lambda walk: walk.length())", "BBCé\ue000🦆🦆"),
    ],
)
def test_order_and_input(tmp_path: Path, expression: str, expected: str) -> None:
    rule, worker = probe(tmp_path, PROBE.format(expression=expression))
    ids = "🦆éB\ue000BC🦆"
    line = [[0, 0], [1000, 0]]
    a = dict(id="A", geometry=line, beside=list(ids))
    others = [dict(id=t, geometry=line, beside=[], pace=1 if t in "B\ue000" else 2) for t in dict.fromkeys(ids)]
    rows = dict(crs="OGC:CRS84", walk=[a, *others])
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        [finding] = judge.all().findings
    assert finding["subjects"] == ["A", *dict.fromkeys(expected)]
    assert finding["measured"] == len(ids)
    assert joined(worker, rows)["findings"] == [finding]
    if "pace" in expression:
        [gap] = joined(worker, dict(crs="OGC:CRS84", walk=[dict(a, beside=["A"])]))["gaps"]
        assert gap["reason"] == "missing_value"
