"""Folder commands share checks and never judge stale or ambiguous builds."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def garden(tmp_path: Path) -> Path:
    source = Path("example/playground")
    rules = tmp_path / "rules"
    rules.mkdir()
    for file in ("schema.toml", "words.py"):
        (tmp_path / file).write_text((source / file).read_text().replace("example.playground.", ""))
    (tmp_path / "map.json").write_bytes(Path("example/data/playground.json").read_bytes())
    for name in ("a", "b", "c"):
        text = (source / "rules/swing_room.py").read_text().replace("example.playground.", "")
        (rules / f"{name}.py").write_text(text.replace("swing.room", f"swing.{name}"))
        (rules / f"{name}.toml").write_bytes((source / "rules/swing_room.toml").read_bytes())
    return tmp_path


def run(path: Path, *args: str, code: int = 0) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=path, capture_output=True, text=True
    )
    assert result.returncode == code, (result.stderr, result.stdout)
    return result.stdout


def test_rebuild(garden: Path) -> None:
    def build() -> str:
        return run(garden, "compile", ".", "--out", "out")

    assert "3 built" in build()
    assert "3 reused" in build()
    first = garden / "out/a.wasm"
    original = first.read_bytes()
    first.write_bytes(b"bad")
    assert "1 built, 2 reused" in build()
    assert first.read_bytes() == original
    for file in ("rules/b.py", "rules/c.toml", "words.py"):
        path = garden / file
        path.write_text(
            path.read_text().replace("apart.", "apart today.").replace("touch", "collide").replace("share,", "use,")
        )
        assert ("3 built" if file == "words.py" else "1 built, 2 reused") in build()


def test_bad_source(garden: Path) -> None:
    command = ["judge", ".", "--map", "map.json", "--json"]
    original = json.loads(run(garden, *command, code=4))
    bad = garden / "rules/b.py"
    bad.write_text("def incomplete(\n")
    built = run(garden, "compile", ".", "--out", "built", code=1)
    assert "2 built, 0 reused, 1 set aside" in built
    assert sorted(f.name for f in (garden / "built").glob("*.wasm")) == ["a.wasm", "c.wasm"]
    checked = run(garden, "check", ".", code=1)
    assert "b.py" in checked and "swing.c" in checked
    report = json.loads(run(garden, *command, code=1))
    assert list(report["builds"]) == ["swing.a", "swing.c"]
    assert report["stopped"][0]["file"] == "rules/b.py"
    for key in ("findings", "gaps"):
        assert report[key] == [item for item in original[key] if item["rule"] != "swing.b"]
    tried = json.loads(run(garden, "try", ".", "--json", code=1))
    assert [item["rule"]["id"] for item in tried["rules"]] == ["swing.a", "swing.c"]
    assert tried["stopped"][0]["file"] == "rules/b.py"
    (garden / "map.json").write_text("{")
    assert json.loads(run(garden, *command, code=3))["problems"][0]["fatal"]


def test_spill_with_a_broken_source(garden: Path) -> None:
    (garden / "rules/b.py").write_text("def incomplete(\n")
    command = ["judge", ".", "--map", "map.json", "--jobs", "2", "--record-passes", "--json"]
    report = json.loads(run(garden, *command, code=1))
    assert list(report["builds"]) == ["swing.a", "swing.c"]
    assert report["findings"] and report["passed"] and report["gaps"]
    assert [stop["file"] for stop in report["stopped"]] == ["rules/b.py"]

    command.extend(["--spill", "spill"])
    # A bad directory must still fail setup, even when the build was incomplete.
    assert run(garden, *command, code=2) == ""
    spill = garden / "spill"
    spill.mkdir()
    assert json.loads(run(garden, *command, code=1)) == report
    assert not list(spill.iterdir())
    (garden / "map.json").write_text("{")
    assert json.loads(run(garden, *command, code=3))["problems"][0]["fatal"]


def test_duplicate_and_bad_settings(garden: Path) -> None:
    path = garden / "rules/c.py"
    original = path.read_text()
    path.write_text(original.replace("swing.c", "swing.a"))
    command = ["judge", ".", "--map", "map.json", "--json"]
    report = json.loads(run(garden, *command, code=1))
    assert list(report["builds"]) == ["swing.b"]
    assert [s["file"] for s in report["stopped"]] == ["rules/a.py", "rules/c.py"]
    assert all("swing.a" in s["why"] for s in report["stopped"])
    assert [s["rule"] for s in report["stopped"]] == ["swing.a", "swing.a"]
    path.write_text(original)
    path.with_suffix(".toml").write_text("[")
    report = json.loads(run(garden, *command, code=1))
    assert list(report["builds"]) == ["swing.a", "swing.b"]
    assert report["stopped"][0]["rule"] == "swing.c"


def test_invalid_examples(garden: Path) -> None:
    file = garden / "rules/c.py"
    file.write_text(file.read_text().partition("EXAMPLES =")[0] + "EXAMPLES = [1]\n")
    report = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))
    assert list(report["builds"]) == ["swing.a", "swing.b"]
    assert "examples" in report["stopped"][0]["why"]
    assert "FAILS" in run(garden, "check", ".", code=1)


def test_try_releases_map(garden: Path) -> None:
    """Each module in a folder used to leave its own copy of the whole map in the session."""
    from loxodrome.rules import core

    run(garden, "compile", ".", "--out", "out")
    args = [str(garden / name) for name in ("out/schema.json", "map.json", "out/a.wasm")]
    previous = core.selected()
    try:
        assert "map" in json.loads(core.try_files(args))
        assert not core.select(core.selected())
    finally:
        core.select(previous)
