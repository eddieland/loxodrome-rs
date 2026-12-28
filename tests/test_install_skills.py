"""Check the installed command in a project with its own skills."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest


def skills(root: Path, *args: str, status: int = 0) -> str:
    result = subprocess.run(
        [Path(sys.executable).parent / "lox", "skills", *args], cwd=root, text=True, capture_output=True
    )
    assert result.returncode == status, result.stdout + result.stderr
    return result.stdout + result.stderr


def test_install_and_update(tmp_path: Path) -> None:
    tree = tmp_path / ".agents/skills"
    link = tmp_path / ".claude/skills/lox-write"
    record = tree / ".loxodrome.json"
    page = tree / "lox-write/SKILL.md"
    helper = tree / "lox-write/references/bin.md"
    skills(tmp_path, "--check", status=1)
    assert not list(tmp_path.iterdir())
    skills(tmp_path)
    assert link.is_symlink() and (link / "SKILL.md").samefile(page)
    skills(tmp_path, "--check")
    original = page.read_bytes()
    previous = record.read_bytes()
    own = tree / "mine/SKILL.md"
    own.parent.mkdir()
    own.write_text("keep")
    # Simulate an earlier wheel, including a retired page.
    saved = json.loads(previous)
    old = tree / "lox-write/references/old.md"
    for path in (page, old):
        path.write_text("old")
        saved[str(path.relative_to(tree))] = hashlib.sha256(path.read_bytes()).hexdigest()
    record.write_text(json.dumps(saved))
    skills(tmp_path, "--check", status=1)
    assert page.read_text() == "old"
    body = helper.read_bytes()
    helper.write_text("local changes")
    assert "bin.md" in skills(tmp_path, status=1)
    assert "bin.md" in skills(tmp_path, "--check", status=1)
    assert page.read_text() == "old"
    assert old.exists() and helper.read_text() == "local changes"
    helper.write_bytes(body)
    skills(tmp_path)
    assert page.read_bytes() == original and not old.exists()
    assert record.read_bytes() == previous
    assert own.read_text() == "keep"
    stamp = page.stat().st_mtime_ns
    skills(tmp_path)
    assert stamp == page.stat().st_mtime_ns
    skills(tmp_path, "--check")


@pytest.mark.parametrize("directory", [".agents/skills", ".agents/skills/lox-write/references", ".claude"])
def test_refuse_redirected_folder(tmp_path: Path, directory: str) -> None:
    target = tmp_path / directory
    target.parent.mkdir(parents=True, exist_ok=True)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target.symlink_to(elsewhere)
    skills(tmp_path, status=2)
    assert not list(elsewhere.iterdir())


def test_foreign_files(tmp_path: Path) -> None:
    foreign = tmp_path / ".claude/skills/lox-port/SKILL.md"
    foreign.parent.mkdir(parents=True)
    foreign.write_text("my own")
    assert "lox-port" in skills(tmp_path, status=1)
    assert foreign.read_text() == "my own"
    assert not (tmp_path / ".agents").exists()


@pytest.mark.parametrize("content", ["{", "[]", '{"../../outside": "no"}'])
def test_broken_record(tmp_path: Path, content: str) -> None:
    record = tmp_path / ".agents/skills/.loxodrome.json"
    record.parent.mkdir(parents=True)
    record.write_text(content)
    skills(tmp_path, status=2)
    assert record.read_text() == content
