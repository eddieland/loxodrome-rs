"""The Makefile and the Python command use the same compiler and reports."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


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


def test_make_and_lox_agree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # try adds coverage to swing_room.wasm. The keep tests need the plain module.
    lox = Path(".venv/bin/lox").resolve()
    monkeypatch.setenv("UV_PROJECT", str(Path.cwd()))
    # Compare the same installed command. An implicit sync here can replace
    # the extension under another worker or block on a simultaneous build.
    monkeypatch.setenv("UV_NO_SYNC", "1")
    # GNU make 4.3 passes -w down from a recursive make, even with -s.
    monkeypatch.setenv("MAKEFLAGS", "w")
    shutil.copy("Makefile", tmp_path)
    for folder in ("example/playground", "example/data"):
        shutil.copytree(folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__", "kinds.*"))
    monkeypatch.chdir(tmp_path)
    rule = "example/playground/rules/swing_room.py"
    use = "example/playground"
    profile = "example/data/busy.toml"
    for direct, via_make in [
        (["try", rule, "--text"], ["try", f"rule={rule}"]),
        (["try", rule, "--json"], ["try", f"rule={rule}", "json=1"]),
        (["judge", use, "--text"], ["judge", f"use={use}"]),
        (["judge", use, "--json", "--profile", profile], ["judge", f"use={use}/", "json=1", f"profile={profile}"]),
    ]:
        cmd = subprocess.run([lox, *direct], capture_output=True)
        assert cmd.returncode == (4 if direct == ["judge", use, "--text"] else 0), cmd.stderr
        for setting in ({}, {"OPENCODE": "1"}, {"LOX_OUTPUT": "text"}, {"LOX_OUTPUT": "json"}):
            output = subprocess.check_output(
                ["make", "-s", "--no-print-directory", *via_make], env={**os.environ, **setting}
            )
            assert output == cmd.stdout, setting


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


def test_describe_and_types_preserve_an_unrecognized_kinds_file(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    (tmp_path / "schema.toml").write_bytes(Path("tests/park/schema.toml").read_bytes())
    kinds = tmp_path / "kinds.py"
    original = b"# Local declarations\r\nGARDEN = ('gate',)\r\n"
    kinds.write_bytes(original)
    for command in ("describe", "types"):
        result = subprocess.run([lox, command, "."], cwd=tmp_path, capture_output=True, text=True)
        assert kinds.read_bytes() == original, command
        assert result.returncode == 2 and not result.stdout, result
        assert "kinds.py differs from the schema" in result.stderr, result
        assert "Move it aside" in result.stderr and "lox check ." in result.stderr, result


@pytest.mark.parametrize("redirected", [False, True])
def test_check_refreshes_same_size_bytecode_in_one_second(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, redirected: bool
) -> None:
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    monkeypatch.delenv("PYTHONPYCACHEPREFIX", raising=False)
    if redirected:
        monkeypatch.setenv("PYTHONPYCACHEPREFIX", str(tmp_path / "prefix"))
    lox = Path(".venv/bin/lox").resolve()
    python = lox.with_name("python")
    schema = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    park = Path("tests/park/schema.toml").read_text()
    read = "import kinds; print(kinds.SCHEMA.version)"
    schema.write_text(park)
    subprocess.run([lox, "check", "."], cwd=tmp_path, check=True)
    before = kinds.stat()
    for flag in ([], ["-O"]):
        assert subprocess.check_output([python, *flag, "-c", read], cwd=tmp_path).strip() == b"2"

    schema.write_text(park.replace("version = 2", "version = 3"))
    subprocess.run([lox, "check", "."], cwd=tmp_path, check=True)
    # Simulate a same-second refresh without depending on the speed of the build machine.
    assert kinds.stat().st_size == before.st_size
    os.utime(kinds, ns=(before.st_atime_ns, before.st_mtime_ns))
    for flag in ([], ["-O"]):
        assert subprocess.check_output([python, *flag, "-c", read], cwd=tmp_path).strip() == b"3"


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


def _offset(tmp_path: Path) -> str:
    (tmp_path / "rules").mkdir()
    source = Path("tests/park")
    name = "rules/slide_offset.py"
    for path in ("schema.toml", "rules/slide_offset.toml"):
        (tmp_path / path).write_text((source / path).read_text())
    (tmp_path / name).write_text((source / name).read_text().replace("from tests.park.", "from "))
    return name


@pytest.mark.parametrize("tied", [False, True])
def test_check_only_suggests_nearest_pin_when_it_moves_the_emitted_pin(tmp_path: Path, tied: bool) -> None:
    file = tmp_path / _offset(tmp_path)
    measurement = "Measured(slide.distance_to(post.place()))"
    text = file.read_text().replace(measurement, measurement + ".at(slide.nearest(post.place()))")
    if tied:
        text = text.replace("[(0, 0), (1, 0)]", "[(0, 0), (5, -5), (10, 0)]")
        text = text.replace("(1, 1.001)", "(5, 5)").replace("mm(1001)", "mm(7071)")
    file.write_text(text)
    result = subprocess.run(
        [Path(".venv/bin/lox").resolve(), "check", "."], cwd=tmp_path, capture_output=True, text=True
    )
    message = result.stdout + result.stderr
    distance = 10000 if tied else 1000
    assert result.returncode and f"the finding points {distance} mm away" in message
    assert ("two places may be equally near, use nearest_pin" in message) == tied


def test_nearest_names_the_line_and_the_point(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    name = _offset(tmp_path)
    text = (tmp_path / name).read_text()
    for bad in ("slide.geometry.nearest(post.place())", "slide.nearest(post.geometry.place())"):
        (tmp_path / name).write_text(
            text.replace("slide.distance_to(post.place())", f"{bad}.distance_to(post.place())")
        )
        result = subprocess.run([lox, "try", name], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode and "slide.nearest(post.place())" in result.stderr, result
        result = subprocess.run([lox, "check", "."], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode and "slide.nearest(post.place())" in result.stderr + result.stdout, result


def test_judge_distinguishes_absent_and_empty_tables(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    _offset(tmp_path)
    data = tmp_path / "rows.json"
    cmd = [str(lox), "judge", "--map", str(data)]

    def report() -> dict[str, object]:
        return dict(json.loads(subprocess.check_output([*cmd, "--json", "--record-passes"], cwd=tmp_path)))

    data.write_text(json.dumps({"crs": "OGC:CRS84"}))
    assert "slide table is absent" in subprocess.check_output(cmd, cwd=tmp_path, text=True)
    missing = report()
    assert missing.pop("missing_tables") == {"slide": ["slide.offset"]}
    assert missing["findings"] == missing["gaps"] == missing["passed"] == []
    data.write_text(json.dumps({"crs": "OGC:CRS84", "slide": []}))
    empty = report()
    assert empty.pop("map_digest") != missing.pop("map_digest")
    assert empty == missing
    slides = [dict(id=id, geometry=[[0, 0], [1000, 0]], posts=["P"]) for id in ("F", "G")]
    data.write_text(json.dumps(dict(crs="OGC:CRS84", slide=slides)))
    out = subprocess.check_output(cmd, cwd=tmp_path, text=True)
    assert "missing_tables" not in report()  # Missing only as a link destination.
    assert "without a verdict: 2" in out and out.count("post table is absent") == 1
    assert 'write "post": []' in out
    data.write_text(json.dumps(dict(crs="OGC:CRS84", slide=slides, post=[])))
    result = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 4 and "schema.missing_target" in result.stdout
    assert "table is absent" not in result.stdout


def test_try_names_missing_starting_tables_even_when_a_link_passes(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    (tmp_path / "rules").mkdir()
    rule = "rules/post_near.py"
    for path in ("schema.toml", rule, "rules/post_near.toml"):
        (tmp_path / path).write_text((Path("tests/park") / path).read_text().replace("from tests.park.", "from "))
    file = tmp_path / "park.json"
    rows = dict(
        crs="OGC:CRS84",
        slide=[dict(id="S", geometry=[[0, 0], [10000, 0]], posts=["P"], age_group="all")],
        post=[dict(id="P", geometry=[0, 0], age_group="all")],
    )
    file.write_text(json.dumps(rows))
    cmd = [str(lox), "try", rule, "--map", str(file)]
    missing = json.loads(subprocess.check_output([*cmd, "--json"], cwd=tmp_path))
    assert missing["map"]["judged"] == 1 and missing["map"]["findings"] == 0
    assert missing["map"]["missing_tables"] == {"net": ["post.near"]}
    message = subprocess.check_output(cmd, cwd=tmp_path, text=True)
    assert "net table is absent" in message and '"net": []' in message
    file.write_text(json.dumps(dict(rows, net=[])))
    complete = json.loads(subprocess.check_output([*cmd, "--json"], cwd=tmp_path))
    assert "missing_tables" not in complete["map"]
    assert complete["map"]["judged"] == 1 and complete["map"]["findings"] == 0
    assert "net table is absent" not in subprocess.check_output(cmd, cwd=tmp_path, text=True)


@pytest.mark.parametrize("suffix", ["rs", "ts"])
def test_check_names_the_rules_it_cannot_check(tmp_path: Path, suffix: str) -> None:
    (tmp_path / "rules").mkdir()
    shutil.copy("tests/park/schema.toml", tmp_path)
    rule = f"rules/post_clear.{suffix}"
    shutil.copy(Path("tests/park") / rule, tmp_path / rule)
    lox = Path(".venv/bin/lox").resolve()
    for mode in ("--text", "--json"):
        run = subprocess.run([lox, mode, "check", "."], cwd=tmp_path, text=True, capture_output=True)
        assert run.returncode == 1, run
        if mode == "--json":
            result = json.loads(run.stdout)
            assert result["rules"] == []
            [issue] = result["cli"]["problems"]
            message = issue["message"] + " " + issue["action"]
        else:
            message = run.stdout
        assert "Checked no rules" in message and f"make try rule={rule}" in message


def test_the_manual_reads_every_command_without_the_engine() -> None:
    """Sphinx itself is not installed here, and the handler asks nothing of it."""
    program = """
import sys
from types import ModuleType

sys.path.insert(0, "docs/python")
sys.modules["sphinx"] = ModuleType("sphinx")
sys.modules["sphinx.application"] = stand_in = ModuleType("sphinx.application")
stand_in.Sphinx = object
import reference
from pathlib import Path

reference.load_stubs(Path("loxodrome/src").resolve())
page = [""]
reference.commands(None, "commands", page)
assert "lox judge" in page[0]
"""
    run = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
