"""The Makefile and the Python command use the same compiler and reports."""

import json
import subprocess
from pathlib import Path


def test_example_judge_reports_bad_profile_as_setup(tmp_path: Path) -> None:
    profile = tmp_path / "profile.toml"
    profile.write_text("[", encoding="utf-8")
    missing_map = tmp_path / "map.json"
    result = subprocess.run(
        [".venv/bin/python", "-m", "example.judge", missing_map, profile], capture_output=True, text=True
    )
    assert result.returncode == 2, result.stdout
    assert not result.stdout
    assert "profile" in result.stderr


def test_make_and_lox_agree() -> None:
    rule = "example/playground/rules/swing_room.py"
    use = "example/playground"
    profile = "example/data/busy.toml"
    for direct, via_make in [
        (["try", rule], ["try", f"rule={rule}"]),
        (["try", rule, "--json"], ["try", f"rule={rule}", "json=1"]),
        (["judge", use], ["judge", f"use={use}"]),
        (["judge", use, "--json", "--profile", profile], ["judge", f"use={use}/", "json=1", f"profile={profile}"]),
    ]:
        cmd = subprocess.run([".venv/bin/lox", *direct], capture_output=True)
        assert cmd.returncode == (4 if direct == ["judge", use] else 0), cmd.stderr
        expected = cmd.stdout
        assert subprocess.check_output(["make", "-s", *via_make]) == expected


def test_build_in_the_schema_directory(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    source = Path("example/playground")
    folder = tmp_path / "rules"
    folder.mkdir()
    (folder / "__init__.py").touch()
    for name in ("schema.toml", "words.py", "rules/swing_room.py", "rules/swing_room.toml"):
        text = (source / name).read_text().replace("from example.playground.", "from ")
        (tmp_path / name).write_text(text)
    (tmp_path / "budgets.toml").write_text('["swing.room"]\ntimes = 2\nwhy = "A large map"\n')
    rule = "rules/swing_room.py"
    # try needs no map and must not import a broken neighbour.
    (folder / "broken.py").write_text("raise RuntimeError()")
    source_file = tmp_path / rule
    source_file.write_text("import os\n" + source_file.read_text())
    result = subprocess.run([lox, "try", rule, "--json"], cwd=tmp_path, capture_output=True, text=True, check=True)
    assert "may rewrite" in result.stderr and "unused imports" in result.stderr
    assert "import os" not in source_file.read_text()
    tried = json.loads(result.stdout)
    assert tried["budget"]["times"] == 2
    assert "wrong" not in tried
    assert any("--map FILE" in hint for hint in tried["look"])
    module = (tmp_path / "target/try/swing_room.wasm").read_bytes()
    assert b"words.py" in module and str(tmp_path).encode() not in module
    failed = subprocess.run([lox, "judge"], cwd=tmp_path, capture_output=True, text=True)
    assert failed.returncode == 2 and "--map FILE" in failed.stderr


def test_hyphen_in_python_folder_is_diagnosed_before_import(tmp_path: Path) -> None:
    folder = tmp_path / "water-park"
    (folder / "rules").mkdir(parents=True)
    (folder / "rules/test.py").write_text("raise AssertionError()")
    (folder / "schema.toml").touch()
    for command in (["check", "water-park"], ["try", "water-park/rules/test.py"]):
        result = subprocess.run(
            [Path(".venv/bin/lox").resolve(), *command], cwd=tmp_path, capture_output=True, text=True
        )
        assert result.returncode == 2
        assert "water_park" in result.stderr and "Python cannot import a folder with a hyphen" in result.stderr
        assert not (folder / "kinds.py").exists()
