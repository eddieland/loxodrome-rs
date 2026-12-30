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


def test_large_counts_keep_their_boundary_and_draw_valid_lines(walk: Path) -> None:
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


@pytest.mark.parametrize(("measure", "limit"), [("gap", 300), ("gap", 1200), ("length", 900), ("fall", 4000)])
@pytest.mark.parametrize("seed", [1, 17, 61])
def test_plain_millimetre_comparisons(walk: Path, measure: str, limit: int, seed: int) -> None:
    """A rule can compare a length in millimetres after dropping its unit."""
    schema = Path("schema.toml")
    if measure == "gap":
        schema.write_text(schema.read_text().replace('holds = "line"', 'holds = "point"'))
    elif measure == "fall":
        schema.write_text(
            schema.read_text().replace('holds = "line"', 'holds = "line_z"\nunit = "mm"\ndatum = "survey"')
        )
    walk.with_suffix(".toml").write_text('max_hits = 0\nwhy = "Check the threshold"\nseverity = "error"\n')
    body = {
        "gap": """for other in near(Walk, walk, meters(2)):
        if walk.precedes(other) and walk.place().distance_to(other.place()).count("mm") < LIMIT:
            return Measured(1)""",
        "length": """if walk.kerb.length().count("mm") < LIMIT:
        return Measured(1)""",
        "fall": """fall = walk.kerb.height_at(walk.start()) - walk.kerb.height_at(walk.end())
    if fall.count("mm") < LIMIT:
        return Measured(1)""",
    }[measure]
    reach = ", reach=meters(2)" if measure == "gap" else ""

    def module(threshold: int) -> bytes:
        walk.write_text(f'''from kinds import Walk
from loxodrome.rules import AtMost, Measured, meters, near, rule

@rule("walk.pace", version=1, limit=AtMost("max_hits"){reach})
def pace(walk: Walk) -> Measured:
    """Check the {measure}."""
    {body.replace("LIMIT", str(threshold))}
    return Measured(0)

EXAMPLES = []
''')
        with patch.dict("sys.modules"):
            return _module(walk)

    modules = [module(limit), module(limit + 1)]
    layout = schema_at(Path(".")).layout
    options = {
        "seed": seed,
        "cases": 64,
        "progress": Path("last"),
        "skip": [],
        "allowed": [],
        "faulty": False,
        "tolerance_mm": 0,
    }
    report = Search(layout, modules, [], {}, walk.name, options).run()
    assert report["refused"] == 0
    assert "failure" in report, report["cases"]
    assert report["failure"]["check"] == "against"
    assert report["failure"]["differences"]


def test_plain_degrees_guide_the_first_drawing(walk: Path) -> None:
    walk.with_suffix(".toml").write_text('max_turn_deg = 30\nwhy = "Direction"\nseverity = "warning"\n')
    walk.write_text('''from kinds import Walk, direction_deg
from loxodrome.rules import AtMost, Measured, rule

@rule("walk.pace", version=1, limit=AtMost("max_turn_deg"))
def pace(walk: Walk) -> Measured:
    """Limit the direction."""
    direction = direction_deg(walk.start(), walk.end())
    if direction is None:
        return Measured.nothing()
    return Measured(round(direction))

EXAMPLES = []
''')
    with patch.dict("sys.modules"):
        engine = fuzz(walk)
    end = json.loads(engine.map(17, 0, False))["walk"][0]["kerb"][1]
    east, north = core.fuzz_xy(end[0], end[1], 0)
    assert east == pytest.approx(1, abs=0.001)
    assert north == pytest.approx(3**0.5, abs=0.001)


def test_one_valid_map_can_still_miss_an_exception() -> None:
    result = subprocess.run(
        [LOX, "fuzz", PARK / "rules/chute_run.py", "--cases", "1", "--json"], capture_output=True, text=True
    )
    [report] = json.loads(result.stdout)["rules"]
    assert report["cases"] == 1 and report["refused"] == 0
    assert report["exceptions"]["missing"] == [{"has_rail": True}]
    assert "exception" in report["incomplete"]
    assert result.returncode == 2


def zones(walk: Path, names: list[str]) -> None:
    schema = Path("schema.toml")
    schema.write_text(
        'limits_by = ["zone"]\n'
        + schema.read_text()
        + """[kind.Zone]
about = "A zone"
[kind.Walk.zone]
link = "Zone"
may_be_none = true
about = "Where the walk lies"
"""
    )
    exceptions = ", ".join(f'{{ where = {{ zone = "{name}" }}, max_pace = 5 }}' for name in names)
    walk.with_suffix(".toml").write_text(f"""max_pace = 10
why = "Steps"
severity = "warning"
except = [{exceptions}]
""")
    walk.write_text('''from kinds import Walk
from loxodrome.rules import AtMost, Measured, rule

@rule("walk.pace", version=1, limit=AtMost("max_pace"))
def pace(walk: Walk) -> Measured:
    """Count the steps."""
    return Measured(walk.pace)

EXAMPLES = []
''')


def test_default_covers_many_zones_without_dropping_maps(walk: Path) -> None:
    zones(walk, [f"Z{i:02}" for i in range(1, 25)])
    short = subprocess.run([LOX, "--json", "fuzz", walk, "--cases", "64"], capture_output=True, text=True)
    assert short.returncode == 2
    data = json.loads(short.stdout)
    [issue] = data["cli"]["problems"]
    assert all(zone in issue["message"] for zone in ("Z22", "Z23", "Z24"))
    assert "--cases 128" in issue["action"] and "example" not in issue["action"]
    [report] = data["rules"]
    assert report["cases"] == 64 and "last" not in report
    for args in ([], ["--cases", "128"]):
        result = subprocess.run([LOX, "--json", "fuzz", walk, *args], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        [report] = json.loads(result.stdout)["rules"]
        assert report["exceptions"] == {"total": 24, "missing": []}
        assert report["cases"] == (128 if args else 67)
        assert report["refused"] == 0


def automatic_search(walk: Path, modules: list[bytes]) -> Search:
    options = {
        "seed": 1,
        "cases": 64,
        "automatic": True,
        "progress": Path("last"),
        "skip": [],
        "allowed": [],
        "faulty": False,
        "tolerance_mm": 0,
    }
    return Search(schema_at(Path(".")).layout, modules, [], {}, walk.name, options)


def test_exception_sweep_keeps_the_original_indices_and_literal_probes(walk: Path) -> None:
    zones(walk, [f"Z{i}" for i in range(24)])
    walk.write_text(walk.read_text().replace("Measured(walk.pace)", "Measured(walk.pace + 100)"))
    with patch.dict("sys.modules"):
        module = _module(walk)
    search = automatic_search(walk, [module])
    search.engine = Mock(wraps=search.engine)
    report = search.run()
    indices = [call.args[1] for call in search.engine.map.call_args_list]
    # Cases 3 to 7 belong to the literal 100. The second exception starts at 11.
    assert indices == [*range(64), *range(65, 78, 3)]
    assert search.probe_end == 64
    assert not report["exceptions"]["missing"]
    [literal] = numbers.coverage(search, schema_at(Path(".")).layout, module, [], {}, walk, {})["numbers"]
    assert literal["drawings"] == 5


def test_many_zones_leave_time_for_an_early_difference(walk: Path) -> None:
    zones(walk, [f"Z{i:03}" for i in range(100)])
    walk.write_text(
        walk.read_text().replace(
            "return Measured(walk.pace)",
            'if walk.kerb.length().count("mm") < 900:\n        return Measured(11)\n    return Measured(0)',
        )
    )
    with patch.dict("sys.modules"):
        reference = _module(walk)
    walk.write_text(walk.read_text().replace("< 900", "< 901"))
    with patch.dict("sys.modules"):
        module = _module(walk)
    search = automatic_search(walk, [module, reference])
    # Charge 10 ms per drawing so a sweep of 100 zones would use the whole
    # second, regardless of machine speed.
    search.engine = Mock(wraps=search.engine)
    search.deadline = 1.0
    with patch("loxodrome.rules.fuzz.search.monotonic", side_effect=lambda: search.engine.map.call_count / 100):
        report = search.run()
    assert "incomplete" not in report
    assert report["cases"] == 5
    assert report["failure"]["check"] == "against"
    assert report["failure"]["index"] == 4


def test_text_limits_missed_selectors_but_json_keeps_every_one(walk: Path) -> None:
    names = [f"Z{i:03}" for i in range(1, 201)]
    zones(walk, names)
    args = ["fuzz", str(walk), "--cases", "64"]
    text = subprocess.run([LOX, "--text", *args], capture_output=True, text=True)
    data = subprocess.run([LOX, "--json", *args], capture_output=True, text=True)
    assert text.returncode == data.returncode == 2
    [report] = json.loads(data.stdout)["rules"]
    assert report["exceptions"]["missing"] == [{"zone": name} for name in names[21:]]
    assert all(name in text.stdout for name in names[21:26])
    assert all(name not in text.stdout for name in names[26:])
    assert "174 more missed exceptions" in text.stdout
    assert "--cases" in text.stdout


def test_refused_zone_leaves_an_exception_unreached(walk: Path) -> None:
    zones(walk, ["bad id"])
    result = subprocess.run([LOX, "fuzz", walk, "--json"], capture_output=True, text=True)
    [report] = json.loads(result.stdout)["rules"]
    assert "error" not in report, report.get("error")
    assert 0 < report["refused"] <= report["cases"]
    assert report["exceptions"]["missing"] == [{"zone": "bad id"}]
    assert "exception" in report["incomplete"]
    assert result.returncode == 2


@pytest.mark.parametrize("check", ["rows", "ids"])
def test_reordering_must_preserve_validity(search: Search, check: str) -> None:
    search.checks = [check]
    search.options["cases"] = 1
    data = json.loads(search.engine.map(17, 0, False))
    before = search._judge(data)
    after = dict(before, invalid=[{"rule": "schema.geometry"}])
    with (
        patch.object(search, "_judge", side_effect=[before, after]),
        patch.object(search.layout, "smaller", return_value=[]),
    ):
        report = search.run()
    assert report["refused_checks"] == {}
    assert report["checks"][check] == 1
    failure = report["failure"]
    assert failure["check"] == check
    assert failure["change"]["part"] == "validity"
    assert failure["actual"]["invalid"] == after["invalid"]
    assert failure["map"] == data and failure["changed"] != data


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


def test_checkpoint_counts_finished_maps_before_the_current_one(search: Search) -> None:
    refuse(search, {3})
    report = search.run()
    saved = json.loads(search.progress.read_bytes())
    assert saved["last"]["index"] == 7
    assert saved["refused"] == report["refused"] == 1
    assert saved["cases"] == 6 and report["cases"] == 7


@pytest.mark.parametrize("indices", [{3}, set(range(7)), set(range(8))])
def test_count_only_usable_drawings(search: Search, indices: set[int], capsys: pytest.CaptureFixture[str]) -> None:
    refuse(search, indices)
    report = search.run()
    assert report["refused"] == len(indices)
    assert report["cases"] == report["checks"]["repeat"] == 8 - len(indices)
    assert ("incomplete" in report) == (len(indices) > 4)
    file = PARK / "rules/post_clear.py"
    report["literals"] = numbers.coverage(search, schema_at(PARK).layout, _module(file), [], {}, file, {})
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
