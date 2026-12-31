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
from tests.park.kinds import Kerb, Walk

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

edge = draw(Kerb, "K", [(0, 3), (1, 3)])
EXAMPLES = [
    Example("Two", [edge, draw(Walk, "A", [(0, 0), (1, 0)], kerb=["K"], beside=["C", "B"]),
                    draw(Walk, "B", [(0, 1), (1, 1)], kerb=["K"], beside=[], pace=1),
                    draw(Walk, "C", [(0, 2), (1, 2)], kerb=["K"], beside=[], pace=2)], fails("A", 2, at=(0, 0))),
    Example("One", [edge, draw(Walk, "A", [(0, 0), (1, 0)], kerb=["K"], beside=["B"]),
                    draw(Walk, "B", [(0, 1), (1, 1)], kerb=["K"], beside=[], pace=1)]),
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
        ("in_order(links)", "BBCQazz"),
        ("in_order(links, key=lambda w: -w.pace)", "CQzzBBa"),
        ("in_order(links, lambda walk: walk.length())", "BBCQazz"),
    ],
)
def test_order_and_input(tmp_path: Path, expression: str, expected: str) -> None:
    rule, worker = probe(tmp_path, PROBE.format(expression=expression))
    ids = "zQBaBCz"
    line = [[0, 0], [1000, 0]]
    a = dict(id="A", geometry=line, kerb=["K"], beside=list(ids))
    others = [dict(id=t, geometry=line, kerb=["K"], beside=[], pace=1 if t in "Ba" else 2) for t in dict.fromkeys(ids)]
    rows = dict(crs="OGC:CRS84", walk=[a, *others])
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        [finding] = judge.all().findings
    assert finding["subjects"] == ["A", *dict.fromkeys(expected)]
    assert finding["measured"] == len(ids)
    assert joined(worker, rows)["findings"] == [finding]
    if "pace" in expression:
        [gap] = joined(worker, dict(crs="OGC:CRS84", walk=[dict(a, beside=["A"])]))["gaps"]
        assert gap["reason"] == "missing_value"


@pytest.mark.parametrize(
    "key",
    [
        "w.pace * 1e308 * 0.0",
        "w.pace * 1e308",
        "-w.pace * 1e308",
        "w.length() * ((w.pace - 1) * 1e308)",
        "m(1) * ((w.pace - 1) * 1e308)",
        "reading(w)",
    ],
)
def test_nonfinite_key_names_the_first_bad_reading(tmp_path: Path, key: str) -> None:
    # Keep the calibration examples finite. Only C in the survey overflows.
    code = PROBE.replace("pace=2", "pace=1").format(expression=f"in_order(links, lambda w: {key})")
    if key == "reading(w)":
        code = "from loxodrome.rules import Length, m\n" + code.replace(
            "@rule", "def reading(w: Walk) -> Length:\n    return m(1) * ((w.pace - 1) * 1e308)\n\n@rule"
        )
    elif "m(1)" in key:
        code = "from loxodrome.rules import m\n" + code
    rule, worker = probe(tmp_path, code)
    line = [[0, 0], [1000, 0]]
    for links in ("BC", "CB", "C"):
        rows = dict(
            crs="OGC:CRS84",
            walk=[
                dict(id="A", geometry=line, kerb=["K"], beside=list(links)),
                dict(id="B", geometry=line, kerb=["K"], beside=[], pace=1),
                dict(id="C", geometry=line, kerb=["K"], beside=[], pace=2),
            ],
        )
        with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
            answer = judge.all(record_passes=True).sorted()
        report = joined(worker, rows)
        assert report["gaps"] == answer.gaps
        assert report["passed"] == answer.passed == ["walk.probe/B", "walk.probe/C"]
        assert report["findings"] == answer.findings == []
        [gap] = answer.gaps
        assert (gap["key"], gap["reason"], gap["about"]) == ("walk.probe/A", "arithmetic", "C")


def test_sorting_self_does_not_assign_symmetric_pairs() -> None:
    use = Use(Path("tests/park"))
    line = [[0, 0], [1000, 0]]
    a = dict(id="A", geometry=line, kerb=["K"], beside=[], pace=3)
    z = dict(id="Z", geometry=line, kerb=["K"], beside=["A", "Z"], pace=9)
    with (
        closing(Map.of_rows(use.schema, dict(crs="OGC:CRS84", walk=[z, a]))) as on,
        closing(Judge(use.schema, use.rule("walk.first"))) as judge,
    ):
        for beside in (["A", "Z"], ["Z", "A"]):
            on.change(dict(crs="OGC:CRS84", walk=[dict(z, beside=beside)]))
            later = next(t for t in core.subjects(judge.judges) if core.id_of(t) == "Z")
            judge.some([later], record_passes=True)
            answer, _ = judge.said()
            assert answer.passed == ["walk.first/Z"]
            assert not answer.gaps
