"""Compile and judge the chute and stream rules copied from the survey guide."""

import json
import math
import random
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import Length, core, m, mm, nearest_gap, position
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map


def test_chute_windows(tmp_path: Path) -> None:
    guide = Path("docs/geometry.md").read_text()
    park = tmp_path / "park"
    rules = park / "rules"
    rules.mkdir(parents=True)
    for folder in (park, rules):
        (folder / "__init__.py").touch()
    (park / "schema.toml").write_text(guide.split("```toml\n", 1)[1].split("```", 1)[0])
    section = guide.split("### How far does a chute fall", 1)[1].split("## Measurements for all three", 1)[0]
    over, within = re.findall(r"```python\n(.*?)\n```", section, re.S)
    (rules / "chute_over.py").write_text(over)
    (rules / "chute_within.py").write_text(within)
    # The same dip on a short chute and on one with room for a full window.
    dip = [[0, 0, 400], [9000, 0, 0], [18000, 0, 200]]
    rows = [{"id": "short", "run": dip}, {"id": "long", "run": [*dip, [54000, 0, 200]]}]
    report = _check_and_judge(tmp_path, {"chute": rows})
    assert [(gap["key"], gap["reason"]) for gap in report["gaps"]] == [("chute.over/short", "too_short")]
    assert {f["key"]: f["measured"] for f in report["findings"]} == {
        "chute.within/short": 400,
        "chute.within/long": 400,
    }


def _check_and_judge(tmp_path: Path, tables: dict[str, object]) -> dict[str, Any]:
    result = subprocess.run(
        [Path(sys.executable).parent / "lox", "check", "--text", "park"], cwd=tmp_path, text=True, capture_output=True
    )
    assert result.returncode == 0, result.stdout + result.stderr

    (tmp_path / "map.json").write_text(json.dumps({"crs": "OGC:CRS84", **tables}))
    judged = subprocess.run(
        [Path(sys.executable).parent / "lox", "judge", "park", "--map", "map.json", "--record-passes", "--json"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )
    assert judged.returncode == 4, judged.stdout + judged.stderr
    report: dict[str, Any] = json.loads(judged.stdout)
    assert not report["stopped"]
    return report


def _stream_rules(park: Path) -> None:
    guide = Path("docs/geometry.md").read_text()
    section = guide.split("### How often does a stream", 1)[1].split("### How far does a chute", 1)[0]
    rules = park / "rules"
    rules.mkdir(parents=True)
    for folder in (park, rules):
        (folder / "__init__.py").touch()
    (park / "schema.toml").write_text(Path("bench/along/schema.toml").read_text())
    for name, code in zip(("swings", "within"), re.findall(r"```python\n(.*?)\n```", section, re.S), strict=True):
        (rules / f"stream_{name}.py").write_text(code.replace("from park.kinds", f"from {park.name}.kinds"))


def test_stream_windows(tmp_path: Path) -> None:
    _stream_rules(tmp_path / "park")

    # A 0.2 mm difference at the start of 20 m of level bank, then a
    # 250 mm narrowing in half a metre. Draw on the real coordinate grid.
    def bank(name: str, *points: tuple[float, float]) -> dict[str, object]:
        return {"id": name, "geometry": [[*position(0, 0, mm(x), mm(y)), 0] for x, y in points]}

    banks = [
        bank("L", (0, 0), (20500, 0)),
        bank("R", (0, 350.2), (10000, 350), (20000, 350), (20500, 100)),
        bank("A", (0, 0), (4000, 0)),
        bank("B", (0, 600), (2000, 450), (4000, 850)),
        # Less than one step, then a drop just over the limit on a cut last step.
        bank("C", (0, 0), (40, 0)),
        bank("D", (40, 0), (40, 100)),
        bank("E", (0, 0), (320, 0)),
        bank("F", (0, 300.3), (320, 300.3), (320, 100)),
    ]
    streams = [
        {"id": "S", "left": ["L"], "right": ["R"]},
        {"id": "T", "left": ["A"], "right": ["B"]},
        {"id": "short", "left": ["C"], "right": ["D"]},
        {"id": "cut", "left": ["E"], "right": ["F"]},
    ]
    report = _check_and_judge(tmp_path, {"bank": banks, "stream": streams})
    assert not report["gaps"]
    assert {"stream.within/T", "stream.within/short"} <= set(report["passed"])
    findings = {f["key"]: f for f in report["findings"]}
    cut = findings["stream.within/cut"]
    assert 200 < cut["measured"] < 200.5
    assert cut["shown"]["to"]["lon_ndeg"] == position(0, 0, mm(320), mm(0))[0]
    swing = findings["stream.swings/S"]
    assert swing["measured"] == 1
    assert swing["at"]["lon_ndeg"] == 0
    assert swing["shown"]["to"]["lon_ndeg"] == position(0, 0, mm(20500), mm(0))[0]
    pinch = findings["stream.within/S"]
    assert pinch["measured"] == pytest.approx(250, abs=0.2)
    assert "bound" not in pinch
    assert pinch["shown"]["to"] == swing["shown"]["to"]
    assert position(0, 0, mm(19450), mm(0))[0] <= pinch["at"]["lon_ndeg"] < swing["shown"]["to"]["lon_ndeg"]
    # On T the second swing, a widening, is the larger one.
    pulse = findings["stream.swings/T"]
    assert pulse["measured"] == 2
    assert pulse["at"]["lon_ndeg"] == position(0, 0, mm(2000), mm(0))[0]
    assert pulse["shown"]["to"]["lon_ndeg"] == position(0, 0, mm(4000), mm(0))[0]


def test_width_window_against_dense_starts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _stream_rules(tmp_path / "width_park")
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    park = Use(Path("width_park"))
    rule = park.rule("stream.within").rule
    rng = random.Random(7201)
    largest = (0.0, 0.0, 0.0)
    for _ in range(500):
        banks = [
            {"id": name, "geometry": [[i * 9000, rng.randint(lo, hi), 0] for i in range(5)]}
            for name, lo, hi in [("L", -3500, 3500), ("R", 4000, 16000)]
        ]
        streams = [{"id": "S", "left": ["L"], "right": ["R"]}]
        on = Map.of_rows(park.schema, {"crs": "OGC:CRS84", "bank": banks, "stream": streams})
        try:
            [number] = core.things(park.schema.kinds.index(rule.kind))
            stream = park.schema.module.Stream(number)
            result = rule.judge(stream).value
            assert isinstance(result, Length)
            found = result.count("mm")
            width = nearest_gap(stream.left, stream.right)
            end = width.length()
            dense = 0.0
            for i in range(0, math.ceil(end.count("mm")), 5):
                start = mm(i)
                low = width.between(start, min(start + m(1), end)).min()
                dense = max(dense, (width.at(start).value - low.value).count("mm"))
            # Clipping the same curve at different offsets can change its
            # last bits. Allow only a trillionth of a millimetre here.
            assert found >= dense - 1e-12
            largest = max(largest, (found - dense, found, dense))
        finally:
            on.close()
    assert tuple(round(v, 2) for v in largest) == (46.64, 1034.59, 987.94)
