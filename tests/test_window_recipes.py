"""Compile and judge the two chute rules copied from the survey guide."""

import json
import re
import subprocess
import sys
from pathlib import Path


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
    result = subprocess.run(
        [Path(sys.executable).parent / "lox", "check", "--text", "park"], cwd=tmp_path, text=True, capture_output=True
    )
    assert result.returncode == 0, result.stdout + result.stderr

    # The same dip on a short chute and on one with room for a full window.
    dip = [[0, 0, 400], [9000, 0, 0], [18000, 0, 200]]
    rows = [{"id": "short", "run": dip}, {"id": "long", "run": [*dip, [54000, 0, 200]]}]
    (tmp_path / "map.json").write_text(json.dumps({"crs": "OGC:CRS84", "chute": rows}))
    judged = subprocess.run(
        [Path(sys.executable).parent / "lox", "judge", "park", "--map", "map.json", "--json"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )
    assert judged.returncode == 4, judged.stdout + judged.stderr
    report = json.loads(judged.stdout)
    assert [(gap["key"], gap["reason"]) for gap in report["gaps"]] == [("chute.over/short", "too_short")]
    assert {f["key"]: f["measured"] for f in report["findings"]} == {
        "chute.within/short": 400,
        "chute.within/long": 400,
    }
