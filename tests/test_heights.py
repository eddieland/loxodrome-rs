"""The same wet chute on two sites, with the ground surveyed at the exit."""

import json
import re
import shutil
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from textwrap import indent
from types import ModuleType
from typing import Any

import pytest
from loxodrome.rules import Height, SchemaError, core, m
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.run import Judge, Map

from tests.test_plain_build import SCHEMA, compile_rule
from tests.test_plain_park import compiled, interpreted
from tests.test_settings_decorator import PARK
from tests.test_units_range import PAGE

pytestmark = pytest.mark.usefixtures("page_engine")

IMPORTS = """from loxodrome.rules import AtMost, Height, Length, Result, check, limit, rule, m, mm, Gap, near, height_at
from loxodrome.rules import Drawn, Example, draw, fails, no_verdict
from tests.park.kinds import Chute, Kerb, Pit
"""
RULE = '''
@rule("chute.level", version=1, severity="error")
def level(
    chute: Chute,
    max_site_m: AtMost[Height] = limit(m(250), exact=True, why="Survey ceiling"),
) -> Result:
    """Check the level at the exit."""
    h = height_at(chute, chute.end())
    return check(READING <= max_site_m, at=chute.end())

EXAMPLES = [
    Example("High", [draw(Chute, "C", geometry=[(0,0,m(260)),(4,0,m(251))])], fails("C", m(251), at=(4,0))),
    Example("Low", [draw(Chute, "C", geometry=[(0,0,m(260)),(4,0,m(250))])]),
    Example("Missing", [draw(Chute, "C", [(0,0),(4,0)])], no_verdict("C","missing_height")),
]
'''
BAD = ["h * 2", "2 * h", "h + h", "h / h", "h < m(1)", "m(1) >= h", "h == m(1)"]


@pytest.mark.parametrize("expression", BAD)
def test_repairs(tmp_path: Path, expression: str) -> None:
    with pytest.raises(TypeError) as python:
        eval(expression, {"h": Height(m(5)), "m": m})
    assert "height.above_datum()" in str(python.value)
    with pytest.raises(SchemaError) as compiler:
        compile_rule(tmp_path, IMPORTS + RULE.replace("READING", f"({expression})"))
    assert str(python.value) in str(compiler.value)


def test_build_explains_mypy_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from loxodrome.rules.build import _validate

    # A cached mypy diagnostic can name a previous run's temporary path.
    monkeypatch.setenv("MYPY_CACHE_DIR", str(tmp_path / "mypy"))
    file = tmp_path / "double.py"
    file.write_text(IMPORTS + RULE.replace("READING", "h * 2"))
    assert _validate([file]) == 1
    assert "height.above_datum()" in capsys.readouterr().err


def test_type_checkers(tmp_path: Path) -> None:
    file = tmp_path / "level.py"
    source = IMPORTS + RULE.replace("READING", "(h + mm(2)) - mm(2)")
    source += "\ndef valid(h: Height) -> Length:\n    return (h + m(1)) - (mm(2) + h) + h.above_datum()\n"
    bad = [*BAD, "h <= length_limit", "m(5) <= ceiling"]
    for i, expression in enumerate(bad):
        source += f"def bad{i}(h: Height, length_limit: AtMost[Length], ceiling: AtMost[Height]) -> object:\n"
        source += f"    return {expression}\n"
    file.write_text(source)
    lines = {i for i, line in enumerate(source.splitlines(), 1) if line.strip() in {"return " + e for e in bad}}
    mypy = subprocess.run(
        [sys.executable, "-m", "mypy", "--no-color-output", "--strict", file], text=True, capture_output=True
    )
    assert {int(n) for n in re.findall(r"level.py:(\d+): error:", mypy.stdout)} == lines, mypy.stdout
    if pyright := shutil.which("pyright"):
        result = subprocess.run(
            [pyright, "--pythonpath", sys.executable, "--outputjson", file], text=True, capture_output=True
        )
        errors = [e for e in json.loads(result.stdout)["generalDiagnostics"] if e["severity"] == "error"]
        assert {e["range"]["start"]["line"] + 1 for e in errors} == lines, errors


def reports(tmp: Path, source: str, rows: str, side: str | None = None) -> dict[str, Any]:
    rule, wasm = compile_rule(tmp, source, side)
    section = json.loads(core.rule_section(wasm))
    assert section["format"] == 4 and section["rule"]["limit"]["value"]["of"] == "Length"
    use = Use(PARK)
    use.rules = [rule]
    with closing(Map.of_rows(SCHEMA, rows)) as on:
        python: dict[str, Any] = json.loads(interpreted(use, rows, ""))
        hosts = [json.loads(compiled(on, "", [("dual.wasm", wasm, rule.source, "")]))]
    inputs = json.dumps(dict(layout=SCHEMA.layout, rows=rows, files=[str(tmp / "dual.wasm")]))
    hosts.extend(
        json.loads(subprocess.check_output(["node", "--input-type=module", "-e", PAGE], input=inputs, text=True))
    )
    for host in hosts:
        for key in ("passed", "pass_readings", "findings", "gaps", "stopped"):
            assert host.get(key) == python.get(key), key
    return python


@pytest.mark.parametrize("beside", [False, True])
def test_ceiling(tmp_path: Path, beside: bool) -> None:
    reading = "Height(h.above_datum()) if h < h + mm(1) and h == mm(1) + h - mm(1) else Height(m(0))"
    source = IMPORTS + RULE.replace("READING", f"({reading})")
    side = None
    if beside:
        source = source.replace(', severity="error"', "").replace(
            'm(250), exact=True, why="Survey ceiling"', "exact=True"
        )
        side = 'severity="error"\nmax_site_m=250\nwhy="Survey ceiling"'
    rows = json.dumps({"crs": "OGC:CRS84", "chute": [{"id": "C", "geometry": [[0, 0, 260000], [40000, 0, 251000]]}]})
    [issue] = reports(tmp_path, source, rows, side)["findings"]
    assert (issue["measured"], issue["unit"], issue["limit"]["value"]) == (251, "m", 250)


def test_step_of_a_ceiling(tmp_path: Path) -> None:
    """A height limit takes the steps of format 4. Only the limit rounds."""
    source = IMPORTS + RULE.replace("READING", "h").replace("exact=True", "round_to=m(0.5)")
    source = source.replace("m(251)", "m(250.5)")
    levels = {"below": 250_249, "step": 250_250, "over": 250_251}
    chutes = [dict(id=id, geometry=[[0, 0, 260_000], [40_000, 0, level]]) for id, level in levels.items()]
    report = reports(tmp_path, source, json.dumps({"crs": "OGC:CRS84", "chute": chutes}))
    assert report["passed"] == ["chute.level/below"]
    assert {i["key"]: i["measured"] for i in report["findings"]} == {
        "chute.level/over": 250.5,
        "chute.level/step": 250.5,
    }


def test_same_fall_on_high_ground(tmp_path: Path) -> None:
    old = PARK / "rules/chute_ends.py"
    before, after = re.findall(r"^```python\n(.*?)^```", Path("docs/heights.md").read_text(), re.M | re.S)
    assert indent(before, "    ") in old.read_text()
    examples = """
def site(h: int, exit_mm: int) -> list[Drawn]:
    return [
        draw(Chute, "C", geometry=[(0,0,mm(h+2000)), (4,0,mm(h+exit_mm))], is_wet=True, into="P"),
        draw(Pit, "P", [(3,-1),(5,-1),(5,1),(3,1)], depth=mm(200)),
        draw(Kerb, "K", geometry=[(4,-1,mm(h)),(4,1,mm(h))]),
    ]
EXAMPLES = [
    Example("Low", site(0,200)),
    Example("High", site(100000,200)),
    Example("Steep", site(100000,300), fails("C",mm(400),at=(4,0))),
]
"""
    chutes, pits, kerbs = [], [], []
    for name, y, ground, fall in [("low", 0, 0, 200), ("high", 50000, 100000, 200), ("steep", 100000, 100000, 300)]:
        end = [40000, y, ground + fall]
        chutes.append(dict(id=name, geometry=[[0, y, ground + 2000], end], is_wet=True, into="P" + name))
        pits.append(
            dict(
                id="P" + name,
                geometry=dict(shell=[[30000, y - 10000], [50000, y - 10000], [50000, y + 10000], [30000, y + 10000]]),
                depth=200,
            )
        )
        kerbs.append(dict(id="K" + name, geometry=[[40000, y - 10000, ground], [40000, y + 10000, ground]]))
    rows = json.dumps(dict(crs="OGC:CRS84", units={"pit": {"depth": "mm"}}, chute=chutes, pit=pits, kerb=kerbs))
    new = reports(tmp_path, IMPORTS + after + examples, rows)
    assert new["passed"] == ["chute.landing/high", "chute.landing/low"], new["gaps"]
    [issue] = new["findings"]
    assert issue["measured"] == 400 and issue["at"] == {"lat_ndeg": 100000, "lon_ndeg": 40000}
    prior = reports(tmp_path, old.read_text(), rows, old.with_suffix(".toml").read_text())
    assert prior["passed"] == ["chute.ends/low"]
    assert [i["measured"] for i in prior["findings"]] == [200200, 200400]


def test_height_setting_names_the_type_to_use(tmp_path: Path) -> None:
    from loxodrome.rules import settings

    source = IMPORTS.replace("rule, m,", "rule, setting, m,") + RULE.replace("READING", "h + allowance_m")
    source = source.replace(
        ") -> Result:", '    allowance_m: Height = setting(m(0), why="Survey allowance"),\n) -> Result:'
    )
    file = tmp_path / "dual.py"
    file.write_text(source)
    hint = "Use Length for a setting"
    with pytest.raises(SchemaError, match=hint):
        settings.read(file)
    with pytest.raises(ValueError, match=hint):
        core.check_plain(str(file), "")
    compile_rule(tmp_path, source.replace("allowance_m: Height", "allowance_m: Length"))


OLD = '''from loxodrome.rules import AtMost, Length, Measured, height_at, rule
from tests.park.kinds import Chute


def level(chute: Chute) -> Length:
    return READING


@rule("chute.old", version=1, severity="error", limit=AtMost("max_level_m", Length, value=5, why="Old"))
def old(chute: Chute) -> Measured:
    """An old rule with the newer function."""
    return Measured(level(chute))
'''


def test_an_old_rule_takes_no_free_height_for_a_length(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    for i, reading in enumerate(
        [
            "height_at(chute, chute.end())",
            "height_at(chute, chute.end()) * 2",
            "chute.geometry.height_at(chute.end())",
            "height_at(chute, chute.end()).above_datum()",
            "height_at(chute, chute.start()) - height_at(chute, chute.end())",
        ]
    ):
        folder = tmp_path / str(i)
        folder.mkdir()
        source = OLD.replace("READING", reading)
        if i > 1:
            compile_rule(folder, source)
            continue
        # Loading leaves the refusal to the compile step. Python alone gives the same one.
        with pytest.raises(AssertionError):
            compile_rule(folder, source)
        said = "write chute.geometry.height_at(place) with your own line for a length above the datum, or return Result"
        assert said in capfd.readouterr().err
        module = ModuleType("dual")
        module.__file__ = str(folder / "dual.py")
        exec(source, module.__dict__)
        with pytest.raises(SchemaError, match=re.escape(said)):
            Judge(SCHEMA, Loaded(module, folder / "dual.py"))
