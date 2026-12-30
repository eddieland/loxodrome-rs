"""Fresh and reused WebAssembly must carry the same declaration."""

import json
import os
import select
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import core, watch

from tests.test_watch import LOX, MAP, RULE, SETTINGS, Record, limit, park, watching


def _fresh(root: Path, source: Path = RULE) -> Record:
    command: list[Path | str] = [LOX, "watch", source, "--map", MAP, "--once", "--json"]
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
        assert "cannot write" in answer()["build"]["error"]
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
    monkeypatch.setattr(sys, "path", [sys.path[0]])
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
        session.close()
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


def test_import_that_previously_failed(tmp_path: Path) -> None:
    park(tmp_path)
    package = tmp_path / "plants"
    package.mkdir()
    (package / "constants.pyi").write_text("COUNT: int\n")
    (package / "choices.py").write_text(
        "try:\n    from plants.constants import COUNT as COUNT\nexcept ImportError:\n    COUNT = 5\n"
    )
    rule = tmp_path / RULE
    rule.write_text(
        "from plants.choices import COUNT\n"
        + RULE.read_text()
        + '\nEXAMPLES = (EXAMPLES[:5] + [Example("Pair", [draw(Post, "P", [(0, 0)]), draw(Post, "Q", [(0, 0.2)])])])[:COUNT]\n'
    )
    with watching(tmp_path) as answer:
        initial = answer()
        assert len(initial["examples"]) == 5 and not initial["judge"]["stopped"]
        constants = package / "constants.py"
        constants.write_text("COUNT = 6\n")
        failed = answer()
        assert failed["examples"]["Pair"] and failed["judge"]["stopped"]
        assert failed["judge"] == _fresh(tmp_path)
        if sys.platform == "linux":
            rule.write_bytes(rule.read_bytes())
            assert answer()["judge"] == failed["judge"]
        constants.unlink()
        assert answer()["judge"] == initial["judge"]


def test_retarget_rule_link(tmp_path: Path) -> None:
    park(tmp_path)
    alias = RULE.with_name("alias.py")
    other = RULE.with_name("other.py")
    (tmp_path / other).write_text(RULE.read_text().replace("mm(300)", "mm(300.3)"))
    (tmp_path / other.with_suffix(".toml")).write_bytes(SETTINGS.read_bytes())
    (tmp_path / alias).symlink_to(RULE.name)
    posts = [dict(id="P", geometry=[0, 0]), dict(id="Q", geometry=[2696, 0])]
    rows = tmp_path / MAP
    rows.write_text(json.dumps(dict(crs="OGC:CRS84", post=posts, slide=[], net=[])))
    with watching(tmp_path, alias) as answer:
        assert not answer()["judge"]["findings"]
        for target, count in [(other, 2), (RULE, 0)]:
            link = tmp_path / alias.with_name("next")
            link.symlink_to(target.name)
            link.replace(tmp_path / alias)
            result = answer()
            assert result["build"]["file"] == str(target)
            assert len(result["judge"]["findings"]) == count
            assert result["judge"] == _fresh(tmp_path, alias)
            if target == other:
                (tmp_path / RULE).touch()
                settings = tmp_path / other.with_suffix(".toml")
                settings.write_text("trial = true\n" + settings.read_text())
                assert answer()["judge"] == _fresh(tmp_path, alias)
            rows.write_text(rows.read_text() + " ")
            assert answer()["judge"] == _fresh(tmp_path, alias)


def test_external_dependencies(tmp_path: Path) -> None:
    root = tmp_path / "park"
    park(root)
    sources = tmp_path / "plants"
    sources.mkdir()
    for version in [5, 6]:
        (sources / str(version)).write_text(f"REVISION = {version}\n")
    choice = tmp_path / "choice"
    choice.symlink_to("plants/5")
    helper = root / RULE.parent / "size.py"
    helper.symlink_to(choice)
    (root / RULE).write_text(
        "from tests.park.rules.size import REVISION\n" + RULE.read_text().replace("version=5", "version=REVISION")
    )
    with watching(root) as answer:
        assert answer()["judge"]["builds"]["post.clear"]["version"] == 5
        next_link = tmp_path / "next"
        next_link.symlink_to("plants/6")
        next_link.replace(choice)
        assert answer()["judge"]["builds"]["post.clear"]["version"] == 6
        helper.unlink()
        helper.hardlink_to(sources / "5")
        assert answer()["judge"]["builds"]["post.clear"]["version"] == 5
        (sources / "5").write_text("REVISION = 7\n")
        assert answer()["judge"]["builds"]["post.clear"]["version"] == 7


def test_external_read_and_missing_path(tmp_path: Path) -> None:
    root = tmp_path / "park"
    park(root)
    choices = tmp_path / "plants/beds.json"
    (root / "beds.py").write_text(
        f"from pathlib import Path\nfile = Path({str(choices)!r})\nCOUNT = int(file.read_text()) if file.is_file() else 6\n"
    )
    (root / RULE).write_text("from beds import COUNT\n" + RULE.read_text() + "\nEXAMPLES = EXAMPLES[:COUNT]\n")
    with watching(root) as answer:
        assert len(answer()["examples"]) == 6
        choices.parent.mkdir()
        choices.write_text("7")
        assert len(answer()["examples"]) == 7
        choices.unlink()
        assert len(answer()["examples"]) == 6
        choices.write_text("8")
        assert len(answer()["examples"]) == 8


def test_default_map_and_override_are_resolved_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    park(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", [sys.path[0]])
    data = MAP.parent / "data"
    data.mkdir()
    MAP.rename(data / "original.json")
    override = Path("target/try") / MAP.parent / SETTINGS.name
    override.parent.mkdir(parents=True)
    override.write_text(limit(1250))
    work = tmp_path / "work"
    work.mkdir()
    before = core.selected()
    session = watch._Watch(work, RULE, data / "original.json", None)
    session.default_map = True
    try:
        first = session.evaluate(session.inputs())
        assert first["judge"]["findings"][0]["limit"]["value"] == 1250
        earlier = data / "a.json"
        earlier.write_text('{"crs":"OGC:CRS84","post":[],"net":[],"slide":[]}')
        assert not session.evaluate(session.inputs())["judge"]["findings"]
        earlier.unlink()
        override.write_text(limit(1300))
        assert session.evaluate(session.inputs())["judge"]["findings"][0]["limit"]["value"] == 1300
    finally:
        session.close()
        if session.opened is not None:
            core.drop_map(session.opened)
        core.select(before)


def test_default_map_keeps_one_diff_stream(tmp_path: Path) -> None:
    park(tmp_path)
    data = tmp_path / MAP.parent / "data"
    data.mkdir()
    (tmp_path / MAP).rename(data / "original.json")
    first = data / "a.json"
    command: list[str | Path] = [LOX, "watch", RULE, "--json"]
    with subprocess.Popen(command, cwd=tmp_path, stdout=subprocess.PIPE) as proc:
        try:
            for turn in range(3):
                if turn == 1:
                    first.write_text('{"crs":"OGC:CRS84","post":[],"net":[],"slide":[]}')
                if turn == 2:
                    first.unlink()
                assert proc.stdout and select.select([proc.stdout], [], [], 30)[0]
                live = json.loads(proc.stdout.readline())
                fresh = json.loads(subprocess.check_output([*command, "--once"], cwd=tmp_path))
                assert live["judge"] == fresh["judge"] and live["diff"] == fresh["diff"]
        finally:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=20) == 130


def test_rule_under_output_folder(tmp_path: Path) -> None:
    target = tmp_path / "target"
    park(target)
    rule = target / RULE
    rule.write_text(RULE.read_text().replace("tests.park.kinds", "target.tests.park.kinds"))
    command: list[str | Path] = [LOX, "watch", Path("target") / RULE, "--json", "--map", target / MAP]
    with subprocess.Popen(command, cwd=tmp_path, stdout=subprocess.PIPE) as proc:
        try:
            for mm in (1500, 1245):
                if mm != 1500:
                    (target / SETTINGS).write_text(limit(mm))
                assert proc.stdout and select.select([proc.stdout], [], [], 30)[0]
                live = json.loads(proc.stdout.readline())
                fresh = json.loads(subprocess.check_output([*command, "--once"], cwd=tmp_path))
                assert live["judge"] == fresh["judge"]
                assert live["judge"]["findings"][0]["limit"]["value"] == mm
        finally:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=20) == 130
