"""Run the guide, including the rule as written outside the checkout."""

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def _blocks() -> list[str]:
    guide = Path("docs/in-and-out.md").read_text()
    blocks = re.findall(r"^```(\w+)\n(.*?)^```$", guide, re.MULTILINE | re.DOTALL)
    assert [kind for kind, _ in blocks] == ["python", "toml", "bash", "python", "python", "python"]
    assert len(blocks) * 2 == guide.count("```")
    return [text for _, text in blocks]


def test_guide(tmp_path: Path) -> None:
    rule, settings, check, west, _, nights = _blocks()
    shutil.copy("example/nightly/schema.toml", tmp_path)
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "pit_depth.py").write_text(rule)
    (rules / "pit_depth.toml").write_text(settings)
    command, *args = shlex.split(check)
    output = subprocess.check_output([Path(sys.executable).with_name(command), *args], text=True, cwd=tmp_path)
    assert "pit.depth: 2 examples" in output
    csv = subprocess.check_output(
        [sys.executable, "-c", west + nights], text=True, env={**os.environ, "TMPDIR": str(tmp_path)}
    )
    assert "gone,fixed,pit.depth/PA" in csv
    assert "still,gaps,pit.depth/PD" in csv


def test_objects_in_memory(tmp_path: Path) -> None:
    pytest.importorskip("shapely")
    _, _, _, west, objects, _ = _blocks()
    rows = """
from types import SimpleNamespace as Row
from shapely import LineString, Point

pits = [Row(id=1, geometry=Point(0, 0), depth_mm=None)]
line = LineString([(0, 0.00001), (0, 0)])
chutes = [Row(id=1, geometry=line, into=1), Row(id=2, geometry=line, into=9)]
"""
    check = """
[missing] = issues
assert missing["rule"] == "schema.missing_target"
assert missing["sources"] == [{"kind": "chute", "id": 2}]
"""
    subprocess.run(
        [sys.executable, "-c", west + rows + objects + check], check=True, env={**os.environ, "TMPDIR": str(tmp_path)}
    )
