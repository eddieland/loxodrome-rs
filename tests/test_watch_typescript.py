"""Changes and errors in the live TypeScript project must match fresh snapshots."""

import json
import os
import shutil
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
    with _watch(tmp_path, source, data=MAP.read_bytes() + b" " * 1024**2) as proc:
        start, _ = _compare(tmp_path, proc, "large map")
        assert start["judge"]["builds"]["post.clear"]["version"] == 5
        for radius in ("301", "302", "303", "bad", "304", "301"):
            (tmp_path / source).write_text(source.read_text().replace("mm(300)", f"mm({radius})"))
            result, _ = _compare(tmp_path, proc, radius)
            assert ("error" in result["build"]) == (radius == "bad")
        (tmp_path / source).write_text(source.read_text().replace("version: 5", "version: 6"))
        changed, _ = _compare(tmp_path, proc, "new version")
        assert changed["judge"]["builds"]["post.clear"]["version"] == 6


@pytest.mark.parametrize(
    ("installed", "inherited"),
    [
        pytest.param(False, False, id="private-install"),
        pytest.param(True, True, id="commented-extends"),
        pytest.param(False, True, id="private-install-commented-extends"),
    ],
)
def test_import_mapping(
    tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch, installed: bool, inherited: bool
) -> None:
    config = tmp_path / "tsconfig.json"
    base = config
    if inherited:
        base = tmp_path / "tsconfig.base.json"
        config.rename(base)
        config.write_text('{\n  // Shared park settings\n  "extends": "./tsconfig.base.json"\n}\n')
    if not installed:
        (tmp_path / "node_modules").unlink()
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(name, tmp_path / name)
        # The private install gets the real checker and lock without network access.
        npm = tmp_path / "npm"
        npm.write_text('#!/bin/sh\nset -eu\n[ "$1" = ci ]\ncp -R "$LOCAL_MODULES" node_modules\n')
        npm.chmod(0o755)
        monkeypatch.setenv("LOCAL_MODULES", str(Path("node_modules").resolve()))
        monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
        monkeypatch.setenv("npm_config_offline", "true")

    with _watch(tmp_path, source) as proc:
        start, _ = _compare(tmp_path, proc, "start")
        assert start["judge"]["findings"]
        good = base.read_bytes()
        settings = json.loads(good)
        settings["compilerOptions"]["paths"]["loxodrome/rules"] = ["./missing.ts"]
        base.write_text(json.dumps(settings))
        broken, _ = _compare(tmp_path, proc, "config alone")
        assert "loxodrome/rules" in broken["build"]["error"]
        rows = json.loads(MAP.read_bytes())
        rows["slide"][0]["geometry"] = [[-10000, 5000], [10000, 5000]]
        (tmp_path / MAP).write_text(json.dumps(rows))
        again, _ = _compare(tmp_path, proc, "map save with missing import")
        assert again["build"] == broken["build"]
        base.write_bytes(good)
        repaired, _ = _compare(tmp_path, proc, "repair import")
        assert repaired["judge"]["findings"] != start["judge"]["findings"]
    assert (tmp_path / "node_modules").is_dir() == installed


def test_inherited_project_outside_checkout(tmp_path: Path, source: Path) -> None:
    root = tmp_path / "park"
    root.mkdir()
    for name in ("typescript", "node_modules"):
        (tmp_path / name).rename(root / name)
    parent = tmp_path / "tsconfig.json"
    parent.write_text(parent.read_text().replace("./typescript/", "./park/typescript/"))
    (root / "tsconfig.json").write_text('{\n  // Shared settings\n  "extends": "../tsconfig.json",\n}\n')
    with _watch(root, source) as proc:
        assert _compare(root, proc, "initial")[0]["judge"]["findings"]
        original = parent.read_bytes()
        parent.write_bytes(original.replace(b"rules.ts", b"missing.ts"))
        assert "loxodrome/rules" in _compare(root, proc, "inherited mapping")[0]["build"]["error"]
        parent.write_bytes(original)
        assert _compare(root, proc, "repair")[0]["judge"]["findings"]
