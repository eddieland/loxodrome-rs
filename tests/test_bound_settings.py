"""Send the same survey reading as exact, at least and at most under each kind of limit."""

import json
from contextlib import closing
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from loxodrome.rules import Example, SchemaError, core, draw, fails, mm
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

from tests.park.kinds import Chute

SCHEMA = Use(Path("tests/park")).schema
REVIEW = '["chute.reading"]\nversion=1\nwhy="review"\n'
SHARED = '[shared]\nversion=2\nwhy="review"\n'
BAND = 'severity="error"\nlow_mm="passage_mm"\n[numbers]\nhigh_mm="headroom_mm"'
# In this probe the flags select the kind of evidence. Keep the same rule
# body, compiled examples and map across the different declarations.
PROBE = '''
from loxodrome.rules import Above, Band, Below, Length, Measured, mm, rule
from tests.park.kinds import Chute

@rule("chute.reading", version=1, limit={limit}, horizon=mm({horizon}))
def reading(chute: Chute) -> Measured:
    """Compare a survey reading."""
    value = chute.geometry.height_at(chute.start())
    if chute.is_wet:
        return Measured(value).lower_bound("missing_height", chute)
    if chute.has_rail:
        return Measured(value).upper_bound("missing_height", chute)
    return Measured(value)
'''


def compile_probe(tmp_path: Path, limit: str, horizon: int, settings: str) -> tuple[Loaded, bytes]:
    path = tmp_path / "reading.py"
    code = PROBE.format(limit=limit, horizon=horizon)
    path.write_text(code)
    module = ModuleType("reading")
    module.__file__ = str(path)
    exec(compile(code, str(path), "exec", dont_inherit=True), module.__dict__)
    rule = Loaded(module, path)
    rule.settings = settings
    edges = {"Band": [(1500, 1501), (3000, 2999)], "Below": [(1499, 1500)], "Above": [(1501, 1500)]}
    for passed, failed in edges[limit.split("(")[0]]:
        for value in (passed, failed):
            chute = draw(Chute, "C", geometry=[(0, 0, mm(value)), (1, 0, mm(0))], is_wet=False, has_rail=False)
            expect = [fails("C", mm(value), at=(0, 0))] if value == failed else []
            rule.examples.append(Example(str(value), [chute], *expect))
    said, wasm = tmp_path / "said.json", tmp_path / "reading.wasm"
    said.write_text(rule.said(SCHEMA))
    assert core.command("compile", [str(path), str(said), str(wasm)]) == 0
    return rule, wasm.read_bytes()


def survey() -> str:
    rows = []
    for direction in ("lower", "upper", "exact"):
        for value in (1499, 1500, 1501, 2000, 2999, 3000, 3001):
            x = (value - 2000) * 1000
            rows.append(
                dict(
                    id=f"{direction}{value}",
                    geometry=[[x, 0, value], [x, 100, 0]],
                    is_wet=direction == "lower",
                    has_rail=direction == "upper",
                )
            )
    return json.dumps(dict(crs="OGC:CRS84", chute=rows))


def joined(module: bytes, profile: str) -> dict[str, Any]:
    worker = Pieces(SCHEMA.layout, [module], profile, record_passes=True)
    cut = worker.cut(survey(), [[0], []])
    plan = cut["plan"]
    assert len(plan["pieces"]) >= 2
    replies = [worker.work(p, rows) for p, rows in zip(plan["pieces"], cut["rows"], strict=True)]
    report: dict[str, Any] = worker.join(plan, reversed(replies))["report"]
    assert not report["stopped"]
    return report


@pytest.mark.parametrize("kind", ["Band", "Below", "Above"])
def test_every_completion_of_the_bounded_reading(tmp_path: Path, kind: str) -> None:
    band = kind == "Band"
    limit = 'Band("low_mm", "high_mm", Length)' if band else f'{kind}("low_mm", Length)'
    rule, wasm = compile_probe(tmp_path, limit, 4000, BAND if band else BAND.split("[numbers]")[0])
    with closing(Map.of_rows(SCHEMA, survey())), closing(Judge(SCHEMA, rule)) as judge:
        judge.remember()
        for low, high, profile in [(1500, 3000, ""), (1600, 2500, SHARED + "passage_mm=1600\nheadroom_mm=2500")]:
            judge.lay(profile=profile)
            actual = judge.all(record_passes=True).sorted()
            report = joined(wasm, profile)
            assert actual.findings == report["findings"]
            assert actual.gaps == report["gaps"]
            assert actual.passed is not None and actual.passed == report["passed"]
            findings = {f["subjects"][0]: f for f in actual.findings}
            gaps = {g["about"] for g in actual.gaps}
            assert all(g["reason"] == "missing_height" for g in actual.gaps)
            for row in json.loads(survey())["chute"]:
                name, value = row["id"], row["geometry"][0][2]
                # All changes of verdict lie within this interval.
                start = value if row["is_wet"] else 0 if row["has_rail"] else value
                end = 4001 if row["is_wet"] else value
                outcomes = {
                    low < v < high if band else v >= low if kind == "Below" else v <= low for v in range(start, end + 1)
                }
                assert (name in gaps) == (len(outcomes) == 2)
                assert (name in findings) == (outcomes == {True})
                assert (f"chute.reading/{name}" in actual.passed) == (outcomes == {False})
                if name in findings:
                    assert findings[name].get("bound") == (
                        "lower" if row["is_wet"] else "upper" if row["has_rail"] else None
                    )
                    assert bool(findings[name]["limit"].get("break_at")) != band


def test_horizon_covers_local_and_shared_ends(tmp_path: Path) -> None:
    settings = 'severity="error"\nlow_mm=1500\nwhy="low"\nrange=[500,2000]\n[numbers]\nhigh_mm={value=3000,why="high",range=[2500,3500]}'
    rule, wasm = compile_probe(tmp_path, 'Band("low_mm", "high_mm", Length)', 3500, settings)
    with closing(Judge(SCHEMA, rule)) as judge:
        for file, profile, name in [
            (BAND, "", "high_mm"),
            (settings.replace("2000", "3501"), "", "low_mm"),
            (settings.replace("3500", "3501"), "", "high_mm"),
            ("", REVIEW + "low_mm=3501", "low_mm"),
            ("", REVIEW + "high_mm=3501", "high_mm"),
            ("", REVIEW + "except=[{where={corner=false},high_mm=3501}]", "high_mm"),
        ]:
            with pytest.raises(SchemaError, match=f"{name}.*horizon"):
                judge.lay(file=file, profile=profile)
            with pytest.raises(ValueError, match=f"{name}.*horizon"):
                Pieces(SCHEMA.layout, [wasm], profile, files={"chute.reading": file})
    rule, wasm = compile_probe(tmp_path, 'Below("low_mm", Length)', 1800, 'severity="error"\nlow_mm=1500\nwhy="low"')
    shared = BAND.split("[numbers]")[0]
    with closing(Judge(SCHEMA, rule)) as judge, pytest.raises(SchemaError, match="low_mm.*horizon"):
        judge.lay(file=shared)
    with pytest.raises(ValueError, match="low_mm.*horizon"):
        Pieces(SCHEMA.layout, [wasm], files={"chute.reading": shared})
