"""Run the guide, including the rule as written outside the checkout."""

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path


def test_guide(tmp_path: Path) -> None:
    guide = Path("docs/in-and-out.md").read_text()
    blocks = re.findall(r"^```(\w+)\n(.*?)^```$", guide, re.MULTILINE | re.DOTALL)
    assert [kind for kind, _ in blocks] == ["python", "toml", "bash", "python", "python"]
    assert len(blocks) * 2 == guide.count("```")
    rule, settings, check, west, nights = [text for _, text in blocks]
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
