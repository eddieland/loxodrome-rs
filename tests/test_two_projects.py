"""Two invented mills with the same names, opened in one Python. No rule may run a file of the other one."""

import os
import subprocess
import sys
from contextlib import chdir, closing
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.command import run
from loxodrome.rules.explain import explain
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

SCHEMA = """name = "mill"
version = 1
crs = "OGC:CRS84"

[kind.Bin]
about = "A grain bin."

[kind.Bin.geometry]
holds = "point"
required = true
about = "Centre of the base."

[kind.Bin.level]
holds = "Length"
unit = "mm"
about = "Grain depth."
"""
EXAMPLES = """
EXAMPLES = [
    Example("Low", [draw(Bin, "A", [(0, 0)], level=mm(0))]),
    Example("High", [draw(Bin, "B", [(0, 0)], level=mm(9000))], fails("B", mm(9000 + EXTRA), at=(0, 0))),
]
"""
OLD = '''from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule

from kinds import Bin
from words import EXTRA


@rule("bin.old", version=1, severity="warning", limit=AtMost("max_mm", Length, value=800, why="Shut the lid."))
def bin_old(bin: Bin) -> Measured:
    """Is the bin too full?"""
    return Measured(bin.level + mm(EXTRA))

'''
PLAIN = '''from loxodrome.rules import AtMost, Example, Length, Result, check, draw, fails, limit, mm, near, rule

from kinds import Bin
from words import EXTRA


@rule("bin.plain", version=1, severity="warning", reach=mm(1000))
def bin_plain(bin: Bin, max_mm: AtMost[Length] = limit(mm(800), round_to=mm(1), why="Shut the lid.")) -> Result:
    """Is the bin too full, with a part for each bin beside it?"""
    beside = mm(0 * len(near(Bin, bin, mm(1000))))
    return check(bin.level + beside + mm(EXTRA) <= max_mm)

'''
MAP = '{"crs": "OGC:CRS84", "units": {"bin": {"level": "mm"}}, "bin": [{"id": "A", "geometry": [0, 0], "level": 500}]}'


def mill(root: Path, extra: int, package: str = "", words: str | None = None) -> Path:
    """A project with its kinds.py, as `lox check` left it. Give the package of its rules and that of words.py."""
    shared = package if words is None else words
    folder = Path(*package.split("."))
    (root / folder / "rules").mkdir(parents=True)
    (root / folder / "schema.toml").write_text(SCHEMA)
    (root / Path(*shared.split(".")) / "words.py").write_text(f"EXTRA = {extra}\n")
    (root / "map.json").write_text(MAP)
    for name, text in (("old", OLD), ("plain", PLAIN)):
        for module, owner in (("kinds", package), ("words", shared)):
            text = text.replace(f"from {module} ", f"from {owner}.{module} " if owner else f"from {module} ")
        (root / folder / f"rules/bin_{name}.py").write_text(text + EXAMPLES)
    code = f"from pathlib import Path; from loxodrome.rules.load import schema_at; schema_at(Path({str(folder)!r}))"
    subprocess.run([sys.executable, "-c", code], cwd=root, check=True)
    assert (root / folder / "kinds.py").is_file()
    return folder


def lox(args: list[str]) -> int:
    """A command as a notebook calls it, in this Python."""
    return run(args, "text", "test")


def found(use: Use) -> list[str]:
    with closing(Map.of_rows(use.schema, MAP)) as on:
        keys = []
        for rule in use.rules:
            with closing(Judge(on.schema, rule)) as judge:
                keys += [finding["key"] for finding in judge.all().findings]
        return keys


@pytest.fixture
def mills(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Only the word differs. All bins of the first are fine and none of the second."""
    first, second = tmp_path / "first", tmp_path / "second"
    mill(first, 0)
    mill(second, 400)
    monkeypatch.chdir(first)
    return first, second


@pytest.mark.parametrize(
    ("one", "other", "words", "named"),
    [
        ("", "", None, "kinds"),
        ("yard.mill", "yard.mill", None, "yard.mill.kinds"),
        ("yard.mill", "yard.silo", "yard", "yard.words"),
        ("mill", "silo", "", "words"),
    ],
)
def test_no_rule_of_another_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, one: str, other: str, words: str | None, named: str
) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    here, there = mill(first, 0, one, words), mill(second, 400, other, words)
    monkeypatch.chdir(second)
    command = [sys.executable, "-c", "from tests.test_two_projects import *; print(found(Use(Path(sys.argv[1]))))"]
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1]))
    alone = subprocess.run([*command, str(there)], env=env, capture_output=True, text=True, check=True)
    assert alone.stdout == "['bin.old/A', 'bin.plain/A']\n"

    monkeypatch.chdir(first)
    park = Use(here)
    assert found(park) == []
    monkeypatch.chdir(second)
    path = sys.path.copy()
    for _ in range(2):
        with pytest.raises(SchemaError) as wrong:
            Use(there)
        assert str(wrong.value) == f"Restart Python because {named} was imported from {first}, not from {second}."
    # A late import in a rule of the first one still finds its own file.
    assert sys.path == path and found(park) == []
    monkeypatch.chdir(first)
    assert found(Use(here)) == []


def test_the_same_project_keeps_its_objects(mills: tuple[Path, Path], capfd: pytest.CaptureFixture[str]) -> None:
    park = Use(Path("."))
    # Ruff would change this file, so check works on a private copy.
    old_file = Path("rules/bin_old.py")
    old_file.write_text(old_file.read_text().replace("mm(EXTRA)", "mm( EXTRA)"))
    assert lox(["check", "."]) == 0 and "rewrite rules/bin_old.py" in capfd.readouterr().err
    assert explain("bin.old/A", Path("."), Path("map.json"))["status"] == "pass"
    for _ in range(2):
        assert lox(["judge", ".", "--map", "map.json"]) == 0
    again = Use(Path("."))
    assert again.schema is park.schema
    old, same = park.rule("bin.old"), again.rule("bin.old")
    assert same.judge is old.judge and same.examples is old.examples
    assert again.module("words.py") is park.module("words.py")
    Path("more").mkdir()
    Path("more/__init__.py").write_text("LEVEL = 3\n")
    assert park.module("more/__init__.py").LEVEL == 3
    assert Use(Path("."), old_file).rules[0].judge.__globals__["EXTRA"] == 0


def test_commands_refuse_the_second_project(mills: tuple[Path, Path], capfd: pytest.CaptureFixture[str]) -> None:
    first, second = mills
    assert lox(["judge", ".", "--map", "map.json"]) == 0
    capfd.readouterr()
    with chdir(second):
        for command in (["check", "."], ["judge", ".", "--map", "map.json"], ["try", "rules/bin_old.py"]):
            assert lox(command) == 2
            said = capfd.readouterr()
            assert f"Restart Python because kinds was imported from {first}" in said.out + said.err
        with pytest.raises(SchemaError, match="Restart Python because"):
            explain("bin.old/A", Path("."), Path("map.json"), rule=Path("rules/bin_old.py"))


def test_a_private_copy_counts_as_its_project(mills: tuple[Path, Path]) -> None:
    """Its modules stay after the copy is gone."""
    first, second = mills
    assert explain("bin.old/A", Path("."), Path("map.json"))["status"] == "pass"
    assert found(Use(Path("."))) == []
    with chdir(second), pytest.raises(SchemaError, match=f"imported from {first}, not from {second}"):
        Use(Path("."))


def test_a_project_left_behind_loads_no_file_from_here(mills: tuple[Path, Path]) -> None:
    park = Use(Path("."))
    with chdir(mills[1]), pytest.raises(SchemaError, match="Restart Python because"):
        park.module("words.py")


def test_a_rule_imported_by_hand(mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """A module without kinds tells nothing of its project. The rule file itself is compared."""
    monkeypatch.syspath_prepend(str(mills[0]))
    Path("rules/bin_old.py").write_text("")
    __import__("rules.bin_old")
    monkeypatch.chdir(mills[1])
    with pytest.raises(SchemaError, match=r"Restart Python because rules\.bin_old was imported from"):
        Use(Path("."))


def test_projects_without_a_common_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mill(tmp_path / "first", 0, "mill")
    mill(tmp_path / "second", 400, "silo")
    for name in ("first", "second"):
        (tmp_path / name / "late.py").write_text(f"NAME = {name!r}\n")
    monkeypatch.chdir(tmp_path / "first")
    one = Use(Path("mill"))
    monkeypatch.chdir(tmp_path / "second")
    other = Use(Path("silo"))
    assert (found(one), found(other)) == ([], ["bin.old/A", "bin.plain/A"])
    # The folder in use comes first on the path, also on the way back.
    monkeypatch.chdir(tmp_path / "first")
    (tmp_path / "first/mill/more.py").write_text("from late import NAME\n")
    assert Use(Path("mill")).module("more.py").NAME == "first"
