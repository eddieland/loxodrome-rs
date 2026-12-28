"""Fresh and reused WebAssembly must carry the same declaration."""

import json
import os
import subprocess
from pathlib import Path

from tests.test_watch import LOX, MAP, RULE, SETTINGS, Record, limit, park, watching


def _fresh(root: Path) -> Record:
    command = [LOX, "watch", RULE, "--map", MAP, "--once", "--json"]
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
