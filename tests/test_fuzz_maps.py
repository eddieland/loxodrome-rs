"""A count in a rule must not stretch its drawing beyond the schema's reach."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import _print, numbers
from loxodrome.rules.fuzz.search import Search
from loxodrome.rules.fuzz.worker import _module
from loxodrome.rules.load import schema_at

from tests.test_fuzz import LOX, PARK, fuzz


@pytest.fixture
def walk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    for name in ("kinds", "rules", "rules.pace"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    Path("schema.toml").write_text("""name = "town"
version = 1
crs = "OGC:CRS84"
[kind.Walk]
about = "A walk"
[kind.Walk.kerb]
holds = "line"
required = true
about = "The edge of the pavement"
[kind.Walk.pace]
holds = "whole number"
required = true
about = "Steps"
""")
    Path("rules").mkdir()
    Path("rules/__init__.py").touch()
    return Path("rules/pace.py")


def test_count_guides_the_field_only(walk: Path) -> None:
    drawings = []
    for limit in (37_998_400, 1, -37_998_400):
        walk.with_suffix(".toml").write_text(f'max_pace = {limit}\nwhy = "Steps"\nseverity = "warning"\n')
        walk.write_text(f'''from kinds import Walk
from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

@rule("walk.pace", version=1, limit=AtMost("max_pace"))
def pace(walk: Walk) -> Measured:
    """Count the steps."""
    return Measured(walk.pace)

EXAMPLES = [
    Example("Enough", [draw(Walk, "A", [(0, 0), (1, 0)], pace={limit})]),
    Example("Too many", [draw(Walk, "B", [(0, 0), (1, 0)], pace={limit + 1})], fails("B", {limit + 1}, at=(0, 0))),
]
''')
        result = subprocess.run([LOX, "fuzz", walk, "--json"], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        [report] = json.loads(result.stdout)["rules"]
        assert report["cases"] == report["checks"]["window"] == 64
        assert report["refused"] == 0
        with patch.dict("sys.modules"):
            engine = fuzz(walk)
        assert engine.examples_pass()
        rows = [json.loads(engine.map(1, i, False))["walk"][0] for i in range(3)]
        assert [row["pace"] for row in rows] == [limit, limit - 1, limit + 1]
        drawings.append([row["kerb"] for row in rows])
    assert drawings[0] == drawings[1] == drawings[2]


def test_extreme_lengths_still_make_valid_lines(walk: Path) -> None:
    walk.with_suffix(".toml").write_text('max_run_um = 37998400000\nwhy = "Length"\nseverity = "warning"\n')
    walk.write_text('''from kinds import Walk
from loxodrome.rules import AtMost, Length, Measured, rule

@rule("walk.length", version=1, limit=AtMost("max_run_um", Length))
def length(walk: Walk) -> Measured:
    """Measure the kerb."""
    return Measured(walk.kerb.length())

EXAMPLES = []
''')
    with patch.dict("sys.modules"):
        engine = fuzz(walk)
    for i in range(64):
        data = engine.map(61, i, False)
        answer = json.loads(engine.run(data, "whole", "", [[], []]))
        assert not answer["invalid"] and not answer.get("stopped")
    end = json.loads(engine.map(61, 0, False))["walk"][0]["kerb"][1]
    assert core.fuzz_xy(end[0], end[1], 0)[0] > 19_000


@pytest.fixture
def search(tmp_path: Path) -> Search:
    file = PARK / "rules/post_clear.py"
    layout = schema_at(PARK).layout
    options = {"seed": 17, "cases": 8, "progress": tmp_path / "last", "skip": [], "allowed": [], "faulty": False}
    return Search(layout, [_module(file)], [], {}, file.name, options)


def refuse(search: Search, indices: set[int]) -> None:
    engine = search.engine

    def draw(seed: int, index: int, faulty: bool) -> str:
        data = json.loads(engine.map(seed, index, faulty))
        if index in indices:
            data["post"][0]["geometry"] = [0, 91_000_000_000]
        return json.dumps(data)

    wrapped = Mock(wraps=engine)
    wrapped.map.side_effect = draw
    search.engine = wrapped


@pytest.mark.parametrize("indices", [{3}, set(range(7)), set(range(8))])
def test_count_only_usable_drawings(search: Search, indices: set[int], capsys: pytest.CaptureFixture[str]) -> None:
    refuse(search, indices)
    report = search.run()
    assert report["refused"] == len(indices)
    assert report["cases"] == report["checks"]["repeat"] == 8 - len(indices)
    assert ("incomplete" in report) == (len(indices) > 4)
    file = PARK / "rules/post_clear.py"
    report["literals"] = numbers.coverage(
        search, schema_at(PARK).layout, _module(file), [], {}, file, report["cases"], {}
    )
    assert report["literals"]["numbers"][0]["drawings"] == len(set(range(3, 8)) - indices)
    _print(report)
    assert f"{len(indices)} refused" in capsys.readouterr().out


def test_loader_errors_and_stops_survive(search: Search) -> None:
    for error in (SchemaError("broken loader"), ValueError("broken engine")):
        with patch.object(search, "_judge", side_effect=error), pytest.raises(type(error), match="broken"):
            search.run()
    with patch.object(search, "_judge", return_value={"invalid": [], "calls": 1, "exceptions": [], "stopped": "trap"}):
        report = search.run()
    assert report["failure"]["check"] == "stop"
    assert report["refused"] == 0


def test_reduction_keeps_the_last_usable_map(search: Search) -> None:
    data = json.loads(search.engine.map(17, 0, False))
    bad = json.loads(json.dumps(data))
    del bad["post"][0]["geometry"]
    failure = {"check": "stop", "actual": {"stopped": "trap"}, "expected": {}}
    with (
        patch.object(search.layout, "smaller", return_value=iter([bad])),
        patch.object(search, "_check", return_value=failure) as check,
    ):
        reduced = search._shrink(data, failure)
    check.assert_not_called()
    assert reduced["map"] == data


def test_refused_window_skips_only_that_check(search: Search) -> None:
    window = search.layout.window

    def change(data: dict[str, object], index: int) -> tuple[dict[str, object], int]:
        part, touches = window(data, index)
        part["post"] = [{"id": "P", "geometry": [0, 91_000_000_000]}]
        return part, touches

    with patch.object(search.layout, "window", side_effect=change):
        report = search.run()
    assert report["cases"] == report["checks"]["repeat"] == 8
    assert report["refused_checks"] == {"window": 8}
    assert "window" in report["untried"]
    assert report["incomplete"] and "failure" not in report


def test_skipping_does_not_lose_a_later_failure(search: Search) -> None:
    search.options.update(seed=61, cases=33)
    refuse(search, {0, 3})
    report = search.run()
    assert report["refused"] == 2 and report["cases"] == 31
    assert report["failure"]["index"] == 32 and report["failure"]["check"] == "ids"
    raw = json.dumps(report["failure"]["map"])
    assert not json.loads(search.engine.run(raw, "whole", "", [[], []]))["invalid"]
