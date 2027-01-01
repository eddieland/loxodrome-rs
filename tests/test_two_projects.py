"""Two invented mills with the same names, opened in one Python. No rule may run a file of the other one."""

import os
import shutil
import subprocess
import sys
from contextlib import chdir, closing
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, load
from loxodrome.rules.command import run
from loxodrome.rules.explain import explain
from loxodrome.rules.load import Use, schema_at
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


def late_rule(folder: Path, name: str, lines: str = "    from late import EXTRA\n") -> None:
    """A rule that imports its word when it runs."""
    text = (OLD + EXAMPLES).replace("from words import EXTRA\n", "").replace("    return", f"{lines}\n    return")
    (folder / f"rules/{name}.py").write_text(text.replace("bin.old", f"bin.{name}").replace("9000 + EXTRA", "9000"))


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


@pytest.fixture(autouse=True)
def nothing_opened_before(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fresh Python has put no folder on its path, and has no conftest of this repository."""
    monkeypatch.setattr(load, "_opened", set(), raising=False)
    monkeypatch.delitem(sys.modules, "conftest", raising=False)


@pytest.mark.parametrize(
    ("one", "other", "words", "named"),
    [
        ("", "", None, "words"),
        ("yard.mill", "yard.mill", None, "yard.mill.words"),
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
    for _ in range(2):
        with pytest.raises(SchemaError) as wrong:
            Use(there)
        assert str(wrong.value) == (
            f"{named} comes from {first}, not from {second}. Open this project in a Python of its own."
        )
    assert found(park) == []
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
        for command, code in (("check .", 1), ("judge . --map map.json", 1), ("try rules/bin_old.py", 2)):
            assert lox([*command.split()]) == code
            said = capfd.readouterr()
            assert f"words comes from {first}, not from {second}." in said.out + said.err


def test_a_private_copy_is_named_as_its_project(mills: tuple[Path, Path], capfd: pytest.CaptureFixture[str]) -> None:
    """Its modules stay after the copy is gone, on both sides."""
    first, second = mills
    assert explain("bin.old/A", Path("."), Path("map.json"))["status"] == "pass"
    assert found(Use(Path("."))) == []
    with chdir(second):
        said = f"words comes from {first}, not from {second}."
        with pytest.raises(SchemaError, match=said):
            Use(Path("."))
        with pytest.raises(SchemaError, match=said):
            explain("bin.old/A", Path("."), Path("map.json"), rule=Path("rules/bin_old.py"))
        assert lox(["find", ".", "bin"]) == 2
        assert said in capfd.readouterr().err


def test_files_that_no_rule_imports(mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """One project with two conftest.py, and a test that imports the schema, as pytest does it."""
    Path("tests").mkdir()
    for file in ("conftest.py", "tests/conftest.py"):
        Path(file).write_text("")
    Path("tests/test_mill.py").write_text("from kinds import SCHEMA\n")
    monkeypatch.syspath_prepend(str(mills[0]))
    monkeypatch.syspath_prepend(str(mills[0] / "tests"))
    __import__("conftest")
    __import__("test_mill")
    assert found(Use(Path("."))) == []


@pytest.mark.parametrize("case", ["setup_logging.py", "tests", "conftest.py", "common"])
def test_a_common_name_that_no_rule_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    mill(first, 0, "mill")
    mill(second, 400, "silo")
    name = case.removesuffix(".py")
    if case == "common":
        # Both link to one folder, and a rule of each uses it.
        (tmp_path / "shared").mkdir()
        (tmp_path / "shared/lid.py").write_text("LID = 0\n")
        for folder in (first / "mill", second / "silo"):
            (folder.parent / case).symlink_to(tmp_path / "shared")
            rule = folder / "rules/bin_old.py"
            rule.write_text(rule.read_text().replace("\n\n", "\nfrom common.lid import LID\n\n", 1))
        name = "common.lid"
    elif case == "tests":
        (first / case).mkdir()
        (first / case / "__init__.py").write_text("")
        (second / case).mkdir()
    else:
        for at, root in enumerate((first, second)):
            (root / case).write_text(f"LEVEL = {at}\n")
    monkeypatch.chdir(first)
    one = Use(Path("mill"))
    __import__(name)
    monkeypatch.chdir(second)
    other = Use(Path("silo"))
    assert (found(one), found(other)) == ([], ["bin.old/A", "bin.plain/A"])


def test_words_imported_by_hand(mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(mills[0]))
    assert __import__("words").EXTRA == 0
    monkeypatch.chdir(mills[1])
    with pytest.raises(SchemaError, match="^words comes from"):
        Use(Path("."))


def test_deleting_what_the_message_names(mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """A helper with the same text in both still holds the word of the first."""
    for folder in mills:
        (folder / "helper.py").write_text("from words import EXTRA as EXTRA\n")
        rule = folder / "rules/bin_old.py"
        rule.write_text(rule.read_text().replace("from words", "from helper"))
    Use(Path("."))
    monkeypatch.chdir(mills[1])
    gone: list[str] = []
    park = None
    for _ in range(9):
        try:
            park = Use(Path("."))
        except SchemaError as wrong:
            gone.append(str(wrong).partition(" ")[0])
            del sys.modules[gone[-1]]
        else:
            break
    assert gone == ["words", "helper", "rules.bin_old", "rules.bin_plain"]
    assert park is not None and found(park) == ["bin.old/A", "bin.plain/A"]


@pytest.mark.parametrize("loaded", [True, False])
def test_a_word_that_only_the_first_has(
    mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, loaded: bool
) -> None:
    """Python would take it from the first folder, which is still on the path."""
    for folder in mills:
        (folder / "rules/bin_plain.py").unlink()
    if not loaded:
        rule = Path("rules/bin_old.py")
        rule.write_text(rule.read_text().replace("from words import EXTRA", "EXTRA = 0"))
    Use(Path("."))
    monkeypatch.chdir(mills[1])
    Path("words.py").unlink()
    rule = Path("rules/bin_old.py")
    rule.rename("rules/bin_other.py")
    for _ in range(2):
        with pytest.raises(SchemaError, match="^words comes from"):
            Use(Path("."))


@pytest.mark.parametrize("keeps_kinds", [True, False])
def test_an_exact_copy_opens(mills: tuple[Path, Path], tmp_path: Path, keeps_kinds: bool) -> None:
    """A test suite copies its project for each test. Only the one with another word is refused."""
    original = Use(Path("."))
    for name in "ab":
        copy = tmp_path / name
        shutil.copytree(mills[0], copy)
        if not keeps_kinds:
            (copy / "kinds.py").unlink()
        with chdir(copy):
            assert found(Use(Path("."))) == []
            assert explain("bin.old/A", Path("."), Path("map.json"))["status"] == "pass"
            assert (copy / "kinds.py").is_file()
            (copy / "words.py").write_text("EXTRA = 400\n")
            with pytest.raises(SchemaError, match=f"^words comes from {mills[0]}, not from {copy}"):
                Use(Path("."))
    assert found(original) == []


def test_the_same_text_can_read_another_file(mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Why the same text is not always enough, even in one file that both link to."""
    shared = mills[0].parent / "words.py"
    shared.write_text('from pathlib import Path\n\nEXTRA = int(Path("extra.txt").read_text())\n')
    for folder, extra in zip(mills, ("0", "400"), strict=True):
        (folder / "extra.txt").write_text(extra)
        (folder / "words.py").unlink()
        (folder / "words.py").symlink_to(shared)
        (folder / "rules/bin_plain.py").unlink()
    assert found(Use(Path("."))) == []
    monkeypatch.chdir(mills[1])
    with pytest.raises(SchemaError, match="^words comes from"):
        Use(Path("."))


def test_measurements_of_another_edition(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The kinds are the same, and both projects would measure with the module of the second."""
    park = Path("tests/park").absolute()
    [module] = (park / "measures").glob("*.wasm")
    for name, more in (("first", b""), ("same", b""), ("other", b"\0\2\1x")):
        folder = tmp_path / name
        (folder / "measures").mkdir(parents=True)
        shutil.copy(park / "schema.toml", folder)
        # A section with a name alone changes nothing but the digest.
        (folder / "measures" / module.name).write_bytes(module.read_bytes() + more)
    for name in ("first", "same"):
        monkeypatch.chdir(tmp_path / name)
        schema_at(Path("."))
    monkeypatch.chdir(tmp_path / "other")
    with pytest.raises(SchemaError, match="^kinds comes from"):
        schema_at(Path("."))


def test_a_late_import_finds_its_own_file(mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    for folder, name in zip(mills, ("first", "second"), strict=True):
        for rule in (folder / "rules").iterdir():
            rule.unlink()
        late_rule(folder, name)
        (folder / "words.py").rename(folder / "late.py")
    park = Use(Path("."))
    assert "late" not in sys.modules
    monkeypatch.chdir(mills[1])
    with pytest.raises(SchemaError, match="^late comes from"):
        Use(Path("."))
    assert found(park) == []


def test_a_project_left_behind_loads_no_file_from_here(mills: tuple[Path, Path]) -> None:
    park = Use(Path("."))
    with chdir(mills[1]), pytest.raises(SchemaError, match="is not below"):
        park.module("words.py")


def test_back_in_the_first_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Python looks first in the folder that was opened last, also when a rule runs."""
    for name, folder, extra in (("first", "mill", 0), ("second", "silo", 400)):
        root = tmp_path / name
        mill(root, extra, folder)
        (root / "late.py").write_text(f"EXTRA = {extra}\n")
        monkeypatch.chdir(root)
        Use(Path(folder))
    monkeypatch.chdir(tmp_path / "first")
    late_rule(Path("mill"), "more")
    rule = Path("mill/rules/more.py")
    rule.write_text(rule.read_text().replace("from kinds", "from mill.kinds"))
    assert found(Use(Path("mill"))) == []


@pytest.mark.parametrize("has_it", [0, 1])
def test_a_late_import_of_a_missing_file(
    mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, has_it: int
) -> None:
    """A rule can go on without the file. It must not find the one of the other project."""
    for folder, name in zip(mills, ("first", "second"), strict=True):
        for rule in (folder / "rules").iterdir():
            rule.unlink()
        lines = "    try:\n        from late import EXTRA\n    except ImportError:\n        EXTRA = 0\n"
        late_rule(folder, name, lines)
    (mills[has_it] / "late.py").write_text("EXTRA = 400\n")
    Use(Path("."))
    monkeypatch.chdir(mills[1])
    with pytest.raises(SchemaError, match="^late comes from"):
        Use(Path("."))
