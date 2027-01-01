"""Parks opened in one Python share its import names."""

import importlib
import sys
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import Use, schema_at

SCHEMA = """name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Post]
about = "A park gate post."
"""


GATE = '''from importlib import import_module
from loxodrome.rules import AtMost, Length, Measured, mm, rule
from kinds import Post

posts = import_module("wor" + "ds").POSTS


@rule("gate.width", version=1, limit=AtMost("max_mm", Length, value=800, why="Keep the gate narrow."))
def width(post: Post) -> Measured:
    """How wide is the gate?"""
    return Measured(mm(posts * 300))
'''


def park(folder: Path) -> Path:
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(SCHEMA)
    return folder


@pytest.mark.parametrize(
    ("file", "name"),
    [
        ("words.py", "words"),
        ("signs/__init__.py", "signs"),
        ("signs/text.py", "signs.text"),
        ("rules/gate.py", "rules.gate"),
        ("yard/words.py", "yard.words"),
    ],
)
def test_imported_elsewhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str, name: str) -> None:
    first, second = tmp_path / "oak", tmp_path / "elm"
    for root in (first, second):
        park(root / "yard")
        source = root / file
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(f'PARK = "{root.name}"\n')
    monkeypatch.syspath_prepend(str(first))
    module = importlib.import_module(name)
    monkeypatch.chdir(second)
    with pytest.raises(SchemaError, match="Python of its own") as error:
        Use(Path("yard"))
    assert all(str(path) in str(error.value) for path in (first / file, second / file))
    assert sys.modules[name] is module


@pytest.mark.parametrize("generated", [True, False])
def test_same_schema_in_two_parks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generated: bool) -> None:
    first, second = park(tmp_path / "oak"), park(tmp_path / "elm")
    monkeypatch.chdir(first)
    schema = schema_at(Path("."))
    if generated:
        (second / "kinds.py").write_bytes(Path("kinds.py").read_bytes())
    monkeypatch.chdir(second)
    with pytest.raises(SchemaError, match="Python of its own") as error:
        schema_at(Path("."))
    assert all(str(root / "kinds.py") in str(error.value) for root in (first, second))
    monkeypatch.chdir(first)
    assert Use(Path(".")).schema is schema


def test_separate_packages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    oak, elm = park(Path("oak")), park(Path("elm"))
    first = Use(oak)
    assert Use(elm).schema is not first.schema
    assert Use(oak).schema is first.schema


def test_rule_found_on_changed_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first, second = park(tmp_path / "oak"), park(tmp_path / "elm")
    for root in (first, second):
        (root / "rules/__init__.py").touch()
        (root / "rules/gate.py").touch()
    monkeypatch.chdir(second)
    monkeypatch.syspath_prepend(str(second))
    monkeypatch.syspath_prepend(str(first))
    with pytest.raises(SchemaError, match="Python of its own") as error:
        Use(Path("."))
    assert all(str(root / "rules/gate.py") in str(error.value) for root in (first, second))


@pytest.mark.parametrize("copy_first", [False, True])
def test_private_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, copy_first: bool) -> None:
    monkeypatch.chdir(park(tmp_path / "oak"))
    Path("words.py").write_text("POSTS = 2\n")
    Path("rules/gate.py").write_text(GATE)
    here = Path(".")
    schema_at(here)
    (tmp_path / "work").mkdir()
    builds = Builds(tmp_path / "work")
    builds.stage(here)
    before = None if copy_first else Use(here)
    with builds.inside():
        copy = Use(here)
    after = Use(here)
    assert copy.rule("gate.width").judge is after.rule("gate.width").judge
    assert copy.module("words.py").POSTS == 2
    if before:
        assert before.schema is after.schema


def test_computed_import_on_changed_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first, second = tmp_path / "oak", park(tmp_path / "elm")
    first.mkdir()
    (first / "words.py").write_text("POSTS = 2\n")
    (second / "words.py").write_text("POSTS = 3\n")
    (second / "rules/gate.py").write_text(GATE)
    monkeypatch.chdir(second)
    monkeypatch.syspath_prepend(str(second))
    monkeypatch.syspath_prepend(str(first))
    with pytest.raises(SchemaError, match="Python of its own") as error:
        Use(Path("."))
    assert all(str(root / "words.py") in str(error.value) for root in (first, second))
