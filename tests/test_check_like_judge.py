"""The parts of check that need no type checker, compiler or build. test_odd_folders.py has the whole."""

import os
import sys
from argparse import Namespace
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from loxodrome.rules import build, command, unwritten
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.unwritten import Unwritten

# The package exports the function under the name of its module.
checking = import_module("loxodrome.rules.check")
A, B, C = (Path(f"rules/{name}.py") for name in "abc")


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Unwritten:
    monkeypatch.chdir(tmp_path)
    Path("mill/rules").mkdir(parents=True)
    return Unwritten(tmp_path / "private")


def test_lines_of_the_author(project: Unwritten) -> None:
    file = Path("mill/rules/a.py")
    file.write_text("import os\na = 1\nb  = 2\n\n\nc = 3; d = 4\ne = 5\n")
    project.texts = {file: b"a = 1\nb = 2\n\n\nc = 3\nd = 4\ne = 5\n"}
    lines = [project.named(f"{file}:{n}:1: bad").split(":")[1] for n in range(1, 9)]
    assert lines == ["2", "3", "4", "5", "6", "6", "7", "7"]
    assert project.named("mill/rules/b.py:2: a.py:2") == "mill/rules/b.py:2: a.py:2"


def test_return_from_the_private_copy(project: Unwritten, capsys: pytest.CaptureFixture[str]) -> None:
    path = sys.path.copy()
    with pytest.raises(SchemaError, match=f"^{project.project}/a.py: bad$"), unwritten.unwritten() as judge:
        os.chdir(judge.private)
        sys.path.insert(0, str(judge.private))
        raise SchemaError(f"{judge.copied(judge.project)}/a.py: bad")
    assert Path.cwd() == project.project and sys.path == path and not judge.private.exists()
    assert not capsys.readouterr().err
    with unwritten.unwritten() as judge:
        judge.texts = {B: b"", A: b""}
    assert "will let Ruff rewrite rules/a.py, rules/b.py to" in capsys.readouterr().err


RUFF = [sys.executable, "-m", "ruff"]
FORMAT = [*RUFF, "format"]
LINT = [*RUFF, "check", "-q", "--select", "F,E", "--fix", "--output-format", "concise"]


def test_ruff_without_writing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same answers and texts as the command that writes."""
    monkeypatch.chdir(tmp_path)
    texts = {
        "clean.py": b"A = 1\n",
        "layout.py": b"A  =  1\r\n",
        "unused.py": b"import os\n\nA = 1\n",
        "both.py": b"import os\nA  =  1; B = 2\n",
        "left.py": b"import os\n\nA = B\n",
    }
    files = [Path(name) for name in texts]
    for name, text in texts.items():
        Path(name).write_bytes(text)
    dry = unwritten._Ruff()
    asked = [dry(step, files) for step in (FORMAT, LINT)]
    assert {str(file): file.read_bytes() for file in files} == texts
    assert Path("clean.py") not in dry.texts and not Path(".ruff_cache").exists()
    wrote = [build._rewrite(step, files) for step in (FORMAT, LINT)]
    assert {file: dry.texts.get(file, file.read_bytes()) for file in files} == {
        file: file.read_bytes() for file in files
    }
    assert [one.returncode for one in asked] == [one.returncode for one in wrote] == [0, 1]
    assert asked[1].stdout == wrote[1].stdout and asked[1].stdout.startswith("left.py:2:5: F821")
    Path("broken.py").write_text("def\n")
    failed = [ruff(FORMAT, [Path("broken.py")]) for ruff in (unwritten._Ruff(), build._rewrite)]
    assert {(one.returncode, one.stderr) for one in failed} == {(2, failed[0].stderr)}


@pytest.mark.parametrize(
    ("file", "age", "waits"),
    [
        ("shared.py", 0, True),
        ("deep/er/lazy.pyi", 0, True),
        ("shared.py", 1, False),
        ("notes.txt", 0, False),
        (".venv/lib.py", 0, False),
        ("target/lib.py", 0, False),
    ],
)
def test_wait_for_the_second_of_a_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str, age: int, waits: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    Path(file).parent.mkdir(parents=True, exist_ok=True)
    Path(file).write_text("")
    os.utime(file, (1000 - age, 1000.9 - age))
    slept: list[float] = []
    monkeypatch.setattr(unwritten, "time", SimpleNamespace(time=lambda: 1000.25, sleep=slept.append))
    unwritten.settle()
    assert slept == [0.75] * waits


def rule(file: Path) -> Any:
    return SimpleNamespace(file=file, examples=[1], rule=SimpleNamespace(id=f"mill.{file.stem}"))


@pytest.mark.parametrize("names", [[], ["mill.a", "mill.b", "mill.a"], [str(A)]])
def test_ok_only_after_the_judge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], names: list[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    names = [str(tmp_path / A) if name.endswith(".py") else name for name in names]
    schema = SimpleNamespace(name="mill", version=1, kinds=[], properties=[])
    every = {str(key): rule(file) for file in (A, B) for key in (file, f"mill.{file.stem}")}
    use = SimpleNamespace(rules=[rule(A), rule(B)], ids={}, schema=schema, rule=every.__getitem__)
    load = Mock(return_value=use)
    load.collect.return_value = use
    monkeypatch.setattr(command, "Use", load)
    checked = SimpleNamespace(errors={A: checking.Diagnostic("a.py:1: bad type", "C008")}, rules={B: rule(B)})
    monkeypatch.setattr(Unwritten, "checked", lambda *_: checked)
    monkeypatch.setattr(
        checking,
        "diagnostics",
        lambda _, one: [checking.Diagnostic("Lid: 1 expected", "E009")] if one.file == A else [],
    )
    given = Namespace(use=Path("."), rule=names, structured=False, issues=[])
    assert command._check(given) == 1
    refused = "FAILS mill.a: 1 examples\n      Lid: 1 expected [E009]\n      a.py:1: bad type [C008]\n"
    passed = "ok    mill.b: 1 examples\n"
    said = capsys.readouterr().out.partition("\n")[2]
    assert said == {0: refused + passed, 1: refused, 3: refused + passed + refused}[len(names)]


def test_a_rule_nobody_checked_is_not_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    schema = SimpleNamespace(name="mill", version=1, kinds=[], properties=[])
    monkeypatch.setattr(command, "Use", lambda _: SimpleNamespace(rule=lambda _: rule(A), ids={}, schema=schema))
    monkeypatch.setattr(Unwritten, "checked", lambda *_: SimpleNamespace(errors={}, rules={}))
    monkeypatch.setattr(checking, "diagnostics", lambda *_: [])
    assert command._check(Namespace(use=Path("."), rule=["mill.a"], structured=False, issues=[])) == 1
    assert "not checked" in capsys.readouterr().out
