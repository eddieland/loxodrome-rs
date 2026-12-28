"""Changes and errors in the live TypeScript project must match fresh snapshots."""

import json
import os
import shutil
import signal
from pathlib import Path

import pytest

from tests.test_watch import MAP, RULE
from tests.test_watch_edits import _compare, _watch

pytestmark = pytest.mark.skipif(
    not Path("node_modules/typescript").is_dir(), reason="install the locked TypeScript checker"
)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    shutil.copytree("typescript", tmp_path / "typescript")
    shutil.copyfile("tsconfig.json", tmp_path / "tsconfig.json")
    (tmp_path / "node_modules").symlink_to(Path("node_modules").resolve())
    return RULE.with_suffix(".ts")


def test_typescript_editions(tmp_path: Path, source: Path) -> None:
    with _watch(tmp_path, source) as proc:
        _compare(tmp_path, proc, "start")
        children = Path(f"/proc/{proc.pid}/task/{proc.pid}/children")
        if children.is_file():
            # Losing only the idle Node process must not lose the next save.
            worker = int(children.read_text())
            node = int(Path(f"/proc/{worker}/task/{worker}/children").read_text())
            os.kill(node, signal.SIGKILL)
        for radius in ("301", "302", "303", "bad", "304", "301"):
            (tmp_path / source).write_text(source.read_text().replace("mm(300)", f"mm({radius})"))
            result, _ = _compare(tmp_path, proc, radius)
            assert ("error" in result["build"]) == (radius == "bad")

        base = tmp_path / "tsconfig.base.json"
        config = tmp_path / "tsconfig.json"
        base.write_bytes(config.read_bytes())
        config.write_text('{"extends":"./tsconfig.base.json"}')
        _compare(tmp_path, proc, "inherited settings")
        settings = json.loads(base.read_bytes())
        settings["compilerOptions"]["paths"]["loxodrome/rules"] = ["./missing.ts"]
        base.write_text(json.dumps(settings))
        broken, _ = _compare(tmp_path, proc, "inherited path changed")
        assert "error" in broken["build"]
        base.write_bytes(Path("tsconfig.json").read_bytes())
        _compare(tmp_path, proc, "repair inherited path")


def test_checker_restarts_after_loading_large_map(tmp_path: Path, source: Path) -> None:
    with _watch(tmp_path, source, data=MAP.read_bytes() + b" " * 1024**2) as proc:
        _compare(tmp_path, proc, "large map")
        children = Path(f"/proc/{proc.pid}/task/{proc.pid}/children")
        if children.is_file():
            assert not children.read_text().strip()
        (tmp_path / source).write_text(source.read_text().replace("version: 5", "version: 6"))
        _compare(tmp_path, proc, "restart")
