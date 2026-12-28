"""Changes and errors in the live TypeScript project must match fresh snapshots."""

import shutil
from pathlib import Path

import pytest

from tests.test_watch import RULE
from tests.test_watch_edits import _compare, _watch


@pytest.mark.skipif(not Path("node_modules/typescript").is_dir(), reason="install the locked TypeScript checker")
def test_typescript_editions(tmp_path: Path) -> None:
    source = RULE.with_suffix(".ts")
    shutil.copytree("typescript", tmp_path / "typescript")
    shutil.copyfile("tsconfig.json", tmp_path / "tsconfig.json")
    (tmp_path / "node_modules").symlink_to(Path("node_modules").resolve())
    with _watch(tmp_path, source) as proc:
        _compare(tmp_path, proc, "start")
        for radius in ("301", "302", "303", "bad", "304", "301"):
            (tmp_path / source).write_text(source.read_text().replace("mm(300)", f"mm({radius})"))
            result, _ = _compare(tmp_path, proc, radius)
            assert ("error" in result["build"]) == (radius == "bad")
