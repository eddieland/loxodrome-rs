"""Slopes, areas and heights in both commands: `lox` and `lox-rs`.

The park rules that limit them, and one more against a level above the datum.
"""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.test_heights import IMPORTS, RULE
from tests.test_rust_command import RUST, Pair

pytestmark = [pytest.mark.usefixtures("rust_command"), pytest.mark.xdist_group("units")]
USE = "tests/park"
LEVELS = {"low": 249_000, "at": 250_000, "over": 251_000}


@pytest.fixture(scope="module")
def slopes(tmp_path_factory: pytest.TempPathFactory) -> Pair:
    pair = Pair(tmp_path_factory.mktemp("slopes"), USE)
    pair.write(f"{USE}/schema.toml", Path(f"{USE}/schema.toml").read_bytes())
    rules = pair.python / USE / "rules"
    shutil.copytree("tests/units/rules", rules, ignore=shutil.ignore_patterns("__pycache__"))
    (rules / "chute_level.py").write_text(IMPORTS + RULE.replace("READING", "h"))
    for file in Path(USE).glob("*.json"):
        pair.write(f"{USE}/{file.name}", file.read_bytes())
    chutes: list[dict[str, Any]] = [
        {"id": id, "geometry": [[0, 0, 260_000], [40_000, 0, level]]} for id, level in LEVELS.items()
    ]
    chutes.append({"id": "flat", "geometry": [[0, 0, None], [40_000, 0, None]]})
    pit = {"id": "P", "geometry": {"shell": [[0, 0], [90_000, 0], [90_000, 90_000]]}}
    pair.write(f"{USE}/heights.json", json.dumps({"crs": "OGC:CRS84", "chute": chutes, "pit": [pit]}).encode())
    pair.build()
    return pair


def test_judge_with_units(slopes: Pair) -> None:
    units = set()
    for file in sorted((slopes.rust / USE).glob("*.json")):
        if file.name != "schema.json":
            line = f"judge {USE} --map {USE}/{file.name} --record-passes --json"
            report = json.loads(slopes.same(line, slopes.any(line)))
            assert len(report["builds"]) == 6, file
            units |= {one["unit"] for one in report["findings"] if "unit" in one}
    assert units >= {"mm/m", "dm2", "m"}
    text = slopes.same(f"judge {USE} --map {USE}/heights.json --text --keep run.lox", 4)
    assert "251 m" in text and " mm/m" in text
    slopes.same("replay run.lox", 0)


def test_modules_with_units(slopes: Pair, tmp_path: Path) -> None:
    """All but judge read modules in Python too, so the folder is the same one."""
    pair = Pair(tmp_path, USE)
    on = f"--map {USE}/heights.json"
    slopes.same(f"judge {USE} {on} --text --keep modules.lox", 4)
    for side in (pair.python, pair.rust):
        shutil.copytree(slopes.rust / USE, side / USE, dirs_exist_ok=True)
        shutil.copy(slopes.rust / "modules.lox", side / "run.lox")
    run = subprocess.run(
        [RUST, "judge", USE, *on.split(), "--record-passes", "--json"], cwd=pair.rust, capture_output=True
    )
    report = json.loads(run.stdout)
    keys = [one["key"] for one in (*report["findings"], *report["gaps"])] + report["passed"]
    assert {"chute.level/over", "chute.level/at", "chute.level/flat", "pit.size/P"} <= set(keys)
    for key in keys:
        pair.same(f"explain {key} {USE} {on} --text", 0)
        pair.same(f"--json explain {key} {USE} {on}", 0)
        pair.same(f"explain {key} run.lox --html page.html", 0)
        assert (pair.python / "page.html").read_bytes() == (pair.rust / "page.html").read_bytes(), key
    pair.same(f"report {USE} {on} --record-passes --time now --out page.html", 4)
    assert (pair.python / "page.html").read_bytes() == (pair.rust / "page.html").read_bytes()
    for query in ("Chute", "height", "--words slope", "--words height above datum --json", "--measurements --json"):
        pair.same(f"find {USE} {query}", 0)
    # A schema that lists the units of a slope itself, with the same and with other scales.
    schema = (pair.rust / USE / "schema.toml").read_text()
    for n, scales in enumerate(('"mm/m" = 1, pct = 10', '"mm/m" = 1, pct = 20', "slight = 1, pct = 10")):
        pair.write(f"new{n}.toml", f"{schema}\n[quantity.Slope]\nunits = {{ {scales} }}\n".encode())
        for form in ("schema-change {} {}", "--json schema-change {} {}"):
            assert pair.any(form.format(USE, f"new{n}.toml")) in (0, 1), scales
