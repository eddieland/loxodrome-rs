"""Only a rule and its generated kinds are checked against Python's imports."""

import importlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import Use, printed, schema_at
from loxodrome.rules.unwritten import unwritten

SCHEMA = """name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Post]
about = "A park gate post."
"""

GATE = '''from loxodrome.rules import AtMost, Length, Measured, mm, rule
from kinds import Post


@rule("gate.width", version=1, limit=AtMost("max_mm", Length, value=800, why="Keep the gate narrow."))
def width(post: Post) -> Measured:
    """How wide is the gate?"""
    return Measured(mm(600))
'''


def park(folder: Path, schema: str = SCHEMA, rule: str = GATE) -> Path:
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(schema)
    (folder / "kinds.py").write_text(printed("python", folder / "schema.toml"))
    (folder / "rules/gate.py").write_text(rule)
    return folder


@pytest.mark.parametrize("file", ["rules/gate.py", "kinds.py"])
def test_different_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str) -> None:
    first = park(tmp_path / "oak")
    if file == "kinds.py":
        second = park(tmp_path / "elm", schema=SCHEMA.replace("gate", "fence"))
    else:
        second = park(tmp_path / "elm", rule=GATE.replace("600", "700"))
    monkeypatch.chdir(first)
    original = Use(Path("."))
    monkeypatch.chdir(second)
    with pytest.raises(SchemaError, match="Python of its own") as error:
        (schema_at if file == "kinds.py" else Use)(Path("."))
    assert all(str(root / file) in str(error.value) for root in (first, second))
    monkeypatch.chdir(first)
    assert Use(Path(".")).rule("gate.width").judge is original.rule("gate.width").judge


def test_rule_found_on_changed_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = park(tmp_path / "oak", rule=GATE.replace("600", "700"))
    second = park(tmp_path / "elm")
    monkeypatch.chdir(second)
    monkeypatch.syspath_prepend(str(second))
    monkeypatch.syspath_prepend(str(first))
    with pytest.raises(SchemaError, match="Python of its own") as error:
        Use(Path("."))
    assert all(str(root / "rules/gate.py") in str(error.value) for root in (first, second))


@pytest.mark.parametrize("name", ["types.py", "tests/__init__.py", "numpy/", "numpy/__init__.py"])
def test_other_names_in_one_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    folder = park(tmp_path / "oak")
    local = folder / name
    if name.endswith("/"):
        local.mkdir()
    else:
        local.parent.mkdir(exist_ok=True)
        local.write_text("raise AssertionError\n")
    package = Path(name).parts[0].removesuffix(".py")
    if package not in sys.modules:
        installed = ModuleType(package)
        installed.__file__ = str(tmp_path / "installed" / name)
        monkeypatch.setitem(sys.modules, package, installed)
    before = sys.modules[package]
    monkeypatch.chdir(folder)
    assert Use(Path(".")).rule("gate.width")
    assert sys.modules[package] is before


def test_notebook_imported_kinds_through_link(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = park(tmp_path / "oak")
    link = tmp_path / "park"
    link.symlink_to(folder, target_is_directory=True)
    monkeypatch.syspath_prepend(str(link))
    kinds = importlib.import_module("kinds")
    monkeypatch.chdir(folder)
    assert Use(Path(".")).schema.module is kinds


@pytest.mark.parametrize("copy_first", [False, True])
def test_private_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, copy_first: bool) -> None:
    monkeypatch.chdir(park(tmp_path / "oak"))
    here = Path(".")
    before = None if copy_first else Use(here)
    with TemporaryDirectory() as work:
        builds = Builds(Path(work))
        builds.stage(here)
        with builds.inside():
            copy = Use(here)
    after = Use(here)
    assert copy.rule("gate.width").judge is after.rule("gate.width").judge
    if before:
        assert before.schema is after.schema


def test_check_keeps_an_unchanged_rule(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(park(tmp_path / "oak"))
    here = Path(".")
    before = Use(here)
    other = Path("rules/path.py")
    other.write_text(GATE.replace("gate.width", "path.width").replace("600", " 600"))
    with unwritten() as check:
        check.texts[other] = other.read_bytes().replace(b" 600", b"600")
        errors: dict[Path, str] = {}
        copy = check.load(here, errors)
        assert not errors
        assert copy.rule("gate.width").judge is before.rule("gate.width").judge
