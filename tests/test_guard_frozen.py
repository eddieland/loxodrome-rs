import subprocess
from pathlib import Path

import pytest

from tests.guard_frozen import NOTES, check


def test_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)

    def tree() -> str:
        subprocess.run(["git", "add", "."], check=True)
        return subprocess.check_output(["git", "write-tree"], text=True).strip()

    notes = Path(NOTES)
    notes.parent.mkdir()
    original = "- X changed because Y. Update Z.\n"
    notes.write_text(original)
    example = Path("tests/frozen/map.json")
    example.parent.mkdir(parents=True)
    example.write_text("{}")
    base = tree()
    Path("live").touch()
    check(base, tree())

    example.unlink()
    for note in ("", "- changed\n", "- A because . Update C.\n"):
        notes.write_text(original + note)
        with pytest.raises(SystemExit):
            check(base, tree())
    addition = "- A changed because B. Update C.\n"
    notes.write_text(addition)
    with pytest.raises(SystemExit):
        check(base, tree())
    notes.write_text(original + addition)
    check(base, tree())
