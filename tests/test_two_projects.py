"""Two invented mills with the same names, side by side in one Python. Each gives what it gives alone."""

import gc
import os
import shutil
import subprocess
import sys
import types
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir, closing
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.command import run
from loxodrome.rules.explain import explain
from loxodrome.rules.load import Use, project, schema_at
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


BOTH = ["bin.old/A", "bin.plain/A"]


def at(root: Path, folder: str = ".") -> Use:
    os.chdir(root)
    return Use(Path(folder))


def late_rules(mills: tuple[Path, Path], lines: str = "    from late import EXTRA\n") -> None:
    """One rule in each, which imports its word when it runs."""
    for root in mills:
        for rule in (root / "rules").iterdir():
            rule.unlink()
        late_rule(root, "late", lines)
        (root / "words.py").rename(root / "late.py")


@pytest.mark.parametrize(
    ("one", "other", "words"),
    [
        ("", "", None),
        ("yard.mill", "yard.mill", None),
        ("yard.mill", "yard.silo", "yard"),
        ("mill", "silo", ""),
    ],
)
def test_side_by_side(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, one: str, other: str, words: str | None) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    here, there = mill(first, 0, one, words), mill(second, 400, other, words)
    command = [sys.executable, "-c", "from tests.test_two_projects import *; print(found(Use(Path(sys.argv[1]))))"]
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1]))
    for root, folder, keys in ((first, here, []), (second, there, BOTH)):
        alone = subprocess.run([*command, str(folder)], cwd=root, env=env, capture_output=True, text=True, check=True)
        assert alone.stdout == f"{keys}\n"

    monkeypatch.chdir(first)
    park, yard = at(first, str(here)), at(second, str(there))
    for _ in range(2):
        again, other_again = at(first, str(here)), at(second, str(there))
        assert [found(use) for use in (park, yard, again, other_again)] == [[], BOTH, [], BOTH]
        # The same objects, as with one project.
        for use, same in ((park, again), (yard, other_again)):
            assert same.schema is use.schema
            assert [rule.judge for rule in same.rules] == [rule.judge for rule in use.rules]
            assert same.rules[0].examples is use.rules[0].examples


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


def test_commands_in_turn(mills: tuple[Path, Path], capfd: pytest.CaptureFixture[str]) -> None:
    for _ in range(2):
        for root, status, keys in zip(mills, ("pass", "finding"), ([], BOTH), strict=True):
            os.chdir(root)
            assert lox(["check", "."]) == 0
            capfd.readouterr()
            assert lox(["judge", ".", "--map", "map.json"]) == (4 if keys else 0)
            assert f"findings: {len(keys)}," in capfd.readouterr().out
            assert lox(["try", "rules/bin_old.py"]) == 0
            assert explain("bin.old/A", Path("."), Path("map.json"))["status"] == status
            assert lox(["find", ".", "bin"]) == 0
            assert "Error" not in capfd.readouterr().err


def test_a_command_leaves_the_names_of_the_notebook(
    mills: tuple[Path, Path], capfd: pytest.CaptureFixture[str]
) -> None:
    """Explain and check can work on a copy, which is gone afterwards."""
    park = Use(Path("."))
    path = sys.path.copy()
    rule = Path("rules/bin_old.py")
    rule.write_text(rule.read_text().replace("mm(EXTRA)", "mm( EXTRA)"))
    assert explain("bin.old/A", Path("."), Path("map.json"))["status"] == "pass"
    assert lox(["check", "."]) == 0
    assert sys.modules["kinds"] is park.schema.module and sys.path == path


def test_names_taken_from_the_first_project(mills: tuple[Path, Path]) -> None:
    park = Use(Path("."))
    kinds = __import__("kinds")
    at(mills[1])
    assert park.schema is kinds.SCHEMA and kinds.Bin.schema is park.schema
    assert __import__("kinds").SCHEMA is not park.schema
    assert found(park) == []


@pytest.mark.parametrize("file", ["first/words.py", "elsewhere/words.py", None])
def test_a_module_of_the_notebook(mills: tuple[Path, Path], file: str | None) -> None:
    """It keeps its place, and the rules get the file of their project."""
    mine = types.ModuleType("words")
    if file:
        mine.__file__ = str(mills[0].parent / file)
    vars(mine)["EXTRA"] = 7000
    sys.modules["words"] = mine
    yard = at(mills[1])
    assert found(yard) == BOTH
    assert sys.modules["words"] is mine
    assert at(mills[1]).rules[0].judge is yard.rules[0].judge


@pytest.mark.parametrize("name", ["conftest.py", "setup_logging.py", "tests/__init__.py"])
def test_files_that_no_rule_imports(mills: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """One project can have two of a name, and pytest imports them as well."""
    for file in (mills[0] / name, mills[0] / "tests/conftest.py", mills[1] / name):
        file.parent.mkdir(exist_ok=True)
        file.write_text("")
    Path("tests/test_mill.py").write_text("from kinds import SCHEMA\n")
    monkeypatch.delitem(sys.modules, "conftest", raising=False)
    monkeypatch.syspath_prepend(str(mills[0]))
    monkeypatch.syspath_prepend(str(mills[0] / "tests"))
    before = [__import__(one) for one in ("conftest", "test_mill")]
    assert found(Use(Path("."))) == [] and found(at(mills[1])) == BOTH
    assert [sys.modules[one] for one in ("conftest", "test_mill")] == before


def test_one_folder_that_both_link_to(mills: tuple[Path, Path], tmp_path: Path) -> None:
    """The same file reads what stands beside it, which differs."""
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared/lid.py").write_text("from pathlib import Path\n\nLID = int(Path('lid.txt').read_text())\n")
    for root, lid in zip(mills, ("0", "400"), strict=True):
        (root / "common").symlink_to(tmp_path / "shared")
        (root / "lid.txt").write_text(lid)
        (root / "rules/bin_plain.py").unlink()
        rule = root / "rules/bin_old.py"
        rule.write_text(rule.read_text().replace("from words import EXTRA", "from common.lid import LID as EXTRA"))
    park, yard = at(mills[0]), at(mills[1])
    assert (found(park), found(yard)) == ([], ["bin.old/A"])


def test_a_word_that_only_the_first_has(mills: tuple[Path, Path]) -> None:
    Use(Path("."))
    (mills[1] / "words.py").unlink()
    for _ in range(2):
        with pytest.raises(SchemaError, match="words"):
            at(mills[1])


def test_copies_of_one_project(mills: tuple[Path, Path], tmp_path: Path) -> None:
    """A test suite copies its project for each test, and changes one of them. A copy that is gone keeps no module."""
    for name, extra in (("a", 0), ("b", 400), ("c", 0)):
        copy = tmp_path / name
        shutil.copytree(mills[0], copy)
        (copy / "kinds.py").unlink()
        (copy / "words.py").write_text(f"EXTRA = {extra}\n")
        assert found(at(copy)) == (BOTH if extra else [])
        assert (copy / "kinds.py").is_file()
        os.chdir(mills[0])
        gone = weakref.ref(sys.modules["rules.bin_old"])
        shutil.rmtree(copy)
        assert found(Use(Path("."))) == []
        with project(root=tmp_path):
            gc.collect()
            assert gone() is None


def test_measurements_of_another_edition(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The kinds are the same. Each schema keeps the module of its own project."""
    park = Path("tests/park").absolute()
    [module] = (park / "measures").glob("*.wasm")
    schemas = []
    monkeypatch.chdir(tmp_path)
    for name, more in (("first", b""), ("other", b"\0\2\1x")):
        folder = tmp_path / name
        (folder / "measures").mkdir(parents=True)
        shutil.copy(park / "schema.toml", folder)
        # A section with a name alone changes nothing but the digest.
        (folder / "measures" / module.name).write_bytes(module.read_bytes() + more)
        os.chdir(folder)
        schemas.append(schema_at(Path(".")))
    layouts = [schema.layout for schema in schemas]
    assert layouts[0] != layouts[1]
    os.chdir(tmp_path / "first")
    assert schema_at(Path(".")) is schemas[0] and [schema.layout for schema in schemas] == layouts


@pytest.mark.parametrize(
    "lines",
    [
        "    from late import EXTRA\n",
        "    from importlib import import_module\n\n    EXTRA = import_module('la' + 'te').EXTRA\n",
    ],
)
def test_an_import_inside_a_function(mills: tuple[Path, Path], lines: str) -> None:
    """It runs when the other project is in place, and again with the module that it got."""
    late_rules(mills, lines)
    park, yard = at(mills[0]), at(mills[1])
    for _ in range(2):
        assert (found(park), found(yard)) == ([], ["bin.late/A"])
    assert at(mills[0]).schema is park.schema
    assert (found(yard), found(park)) == (["bin.late/A"], [])


@pytest.mark.parametrize("has_it", [0, 1])
def test_a_late_import_of_a_missing_file(mills: tuple[Path, Path], has_it: int) -> None:
    """A rule can go on without the file. It must not find the one of the other project."""
    late_rules(mills, "    try:\n        from late import EXTRA\n    except ImportError:\n        EXTRA = 0\n")
    (mills[1 - has_it] / "late.py").unlink()
    (mills[has_it] / "late.py").write_text("EXTRA = 400\n")
    uses = [at(root) for root in mills]
    want = [["bin.late/A"] if at == has_it else [] for at in (0, 1)]
    assert [found(use) for use in uses * 2] == want * 2


def test_threads_take_turns(mills: tuple[Path, Path]) -> None:
    late_rules(mills)
    park, yard = at(mills[0]), at(mills[1])
    with ThreadPoolExecutor(4) as pool:
        said = list(pool.map(found, [park, yard] * 40))
    assert said == [[], ["bin.late/A"]] * 40


def test_a_folder_and_a_file_of_one_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Here `yard` is a folder of the first project and a file of the second."""
    monkeypatch.chdir(tmp_path)
    mill(tmp_path / "first", 0, "yard.mill")
    mill(tmp_path / "second", 400)
    (tmp_path / "second/yard.py").write_text("YARD = 1\n")
    rule = tmp_path / "second/rules/bin_old.py"
    rule.write_text(rule.read_text().replace("from words", "from yard import YARD as YARD\nfrom words"))
    for _ in range(2):
        assert found(at(tmp_path / "first", "yard/mill")) == []
        assert found(at(tmp_path / "second")) == BOTH


def test_a_project_left_behind_loads_no_file_from_here(mills: tuple[Path, Path]) -> None:
    park = Use(Path("."))
    with chdir(mills[1]), pytest.raises(SchemaError, match="is not below"):
        park.module("words.py")
