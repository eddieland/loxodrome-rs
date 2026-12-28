"""Fresh and reused WebAssembly must carry the same declaration."""

import json
import os
import subprocess
from pathlib import Path

import pytest
from loxodrome.rules import core, watch

from tests.test_watch import LOX, MAP, RULE, SETTINGS, Record, limit, park, watching


def _fresh(root: Path) -> Record:
    command: list[Path | str] = [LOX, "watch", RULE, "--map", MAP, "--once", "--json"]
    result = subprocess.run(command, cwd=root, capture_output=True)
    assert result.returncode in (0, 1), result.stderr
    return dict(json.loads(result.stdout)["judge"])


def test_rounding_is_restored(tmp_path: Path) -> None:
    park(tmp_path)
    settings = tmp_path / SETTINGS
    rounded = limit(1100)
    exact = rounded + '\n[comparison]\nmin_room_mm = "exact"\n'
    settings.write_text(exact)
    with watching(tmp_path) as answer:
        assert answer()["judge"] == _fresh(tmp_path)
        for text in (rounded, exact, limit(1280), rounded):
            settings.write_text(text)
            assert answer()["judge"] == _fresh(tmp_path)


def test_same_size_replacement_and_undo(tmp_path: Path) -> None:
    park(tmp_path)
    source = tmp_path / RULE
    stamp = source.stat()
    original = source.read_bytes()
    revised = original.replace(b"mm(300)", b"mm(301)")
    assert original != revised and len(original) == len(revised)
    with watching(tmp_path) as answer:
        first = answer()["judge"]
        for text in (revised, original, revised):
            source.write_bytes(text)
            os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            result = answer()["judge"]
            assert result == _fresh(tmp_path)
            assert (result == first) == (text == original)


def test_nested_kinds_is_a_helper(tmp_path: Path) -> None:
    park(tmp_path)
    helper = tmp_path / RULE.parent / "kinds.py"
    helper.write_text("REVISION = 5\n")
    source = "from tests.park.rules.kinds import REVISION\n" + RULE.read_text().replace("version=5", "version=REVISION")
    (tmp_path / RULE).write_text(source)
    with watching(tmp_path) as answer:
        assert answer()["judge"] == _fresh(tmp_path)
        helper.write_text("REVISION = 6\n")
        changed = answer()["judge"]
        assert changed["builds"]["post.clear"]["version"] == 6
        assert changed == _fresh(tmp_path)


def test_import_cannot_change_the_next_build(tmp_path: Path) -> None:
    park(tmp_path)
    helper = tmp_path / RULE.parent / "revision.py"
    helper.write_text("REVISION = 5\n")
    source = "from tests.park.rules.revision import REVISION\n" + RULE.read_text().replace(
        "version=5", "version=REVISION"
    )
    (tmp_path / RULE.parent / "__init__.py").write_text(
        "from pathlib import Path\n"
        'if Path("tests/park/rules/post_clear.py").read_text().startswith("# edit"):\n'
        '    Path("tests/park/rules/revision.py").write_text("REVISION = 6")\n'
    )
    (tmp_path / RULE).write_text("# edit\n" + source)
    with watching(tmp_path) as answer:
        assert answer()["judge"]["builds"]["post.clear"]["version"] == 6
        (tmp_path / RULE).write_text(source)
        assert answer()["judge"] == _fresh(tmp_path)
    assert helper.read_text() == "REVISION = 5\n"


def test_replacement_during_lookup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither a cache hit nor a late map read may be filed under the wrong generation."""
    park(tmp_path)
    source = (tmp_path / RULE).read_text()
    other = tmp_path / "versions"
    other.mkdir()
    for version in (5, 6):
        (other / str(version)).write_text(source.replace("version=5", f"version={version}"))
    monkeypatch.chdir(tmp_path)
    before = core.selected()
    work = tmp_path / "work"
    work.mkdir()
    session = watch._Watch(work, RULE, MAP, None)

    def swap(version: int) -> None:
        link = tmp_path / "next"
        link.write_bytes((other / str(version)).read_bytes())
        link.replace(RULE)

    try:
        swap(6)
        session.evaluate(session.inputs())
        swap(5)
        expected = session.inputs()
        swap(6)
        with pytest.raises(watch._Changed):
            session.evaluate(expected)
        swap(5)
        assert session.evaluate(session.inputs())["judge"]["builds"]["post.clear"]["version"] == 5
        data = MAP.read_text()
        MAP.write_text(data + " ")
        expected = session.inputs()
        MAP.write_text(data.replace("4500", "5000"))
        with pytest.raises(watch._Changed):
            session.evaluate(expected)
        assert session.raw == data
    finally:
        if session.opened is not None:
            core.drop_map(session.opened)
        core.select(before)


def test_imported_package_beside_the_park(tmp_path: Path) -> None:
    park(tmp_path)
    package = tmp_path / "garden"
    package.mkdir()
    helper = package / "constants.py"
    helper.write_text("REVISION = 5\n")
    source = "from garden.constants import REVISION\n" + RULE.read_text() + "\nEXAMPLES = EXAMPLES[:REVISION]\n"
    (tmp_path / RULE).write_text(source)
    with watching(tmp_path) as answer:
        first = answer()
        assert len(first["examples"]) == 5
        assert first["judge"] == _fresh(tmp_path)
        helper.write_text("REVISION = 6\n")
        changed = answer()
        assert len(changed["examples"]) == 6
        assert changed["judge"] == _fresh(tmp_path)
        # A namespace can acquire an initializer without changing any
        # of the previously imported files.
        (package / "__init__.py").write_text("from . import constants\nconstants.REVISION = 7\n")
        changed = answer()
        assert len(changed["examples"]) == 7
        assert changed["judge"] == _fresh(tmp_path)


def test_private_cargo_target_needs_a_newer_input(tmp_path: Path) -> None:
    session = watch._Watch(tmp_path, RULE.with_suffix(".rs"), MAP, None)
    target = tmp_path / "cargo"
    target.mkdir()
    key = str(session.file)
    previous = {key: (1, 1, 1, 80)}
    session.cargo = (20, previous)
    session._prepare_target({key: (1, 21, 21, 80)})
    assert target.is_dir()
    # A different inode with the original mtime can fool Cargo.
    session.cargo = (20, previous)
    session._prepare_target({key: (2, 1, 21, 80)})
    assert not target.exists()
    # An interrupted build may leave an incomplete target.
    target.mkdir()
    session._prepare_target(previous)
    assert not target.exists()
