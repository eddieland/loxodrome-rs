"""Count actual compiler calls while changing one input at a time."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PARK = Path("example/playground")
SWING = PARK / "rules/swing_room"


def test_check_judge_and_single_file_share_python_build(tmp_path: Path) -> None:
    def run(*args: str, status: int = 0) -> dict[str, Any]:
        result = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", "--json", *args],
            cwd=tmp_path,
            text=True,
            capture_output=True,
        )
        assert result.returncode == status, result.stderr
        report: dict[str, Any] = json.loads(result.stdout)
        return report

    shutil.copytree(PARK, tmp_path / PARK, ignore=shutil.ignore_patterns("kinds.*", "*.ts", "*.rs", "__pycache__"))
    shutil.copy("example/data/playground.json", tmp_path / "map.json")
    run("check", str(PARK))
    module = tmp_path / "target/try" / PARK / "swing_room.wasm"
    os.utime(module, (1, 1))
    run("judge", str(PARK), "--map", "map.json", status=4)
    assert module.stat().st_mtime == 1
    assert run("compile", str(SWING.with_suffix(".py")))["reused"] == 1
    assert module.stat().st_mtime == 1
    # Even an edit that leaves the generated layout identical changes the schema input.
    with (tmp_path / PARK / "schema.toml").open("a") as out:
        out.write("\n# Seats\n")
    assert run("compile", str(PARK))["reused"] == 0
