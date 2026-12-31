"""How check uses the judge's own checker. No type checker, compiler or build runs here."""

import os
import sys
import zlib
from argparse import Namespace
from collections.abc import Callable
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
def judged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., tuple[list[Path], Any]]:
    """Which files the judge's checker got, and what it left."""
    monkeypatch.chdir(tmp_path)
    Path("rules").mkdir()
    for file in (A, B):
        file.write_text(f'@rule("mill.{file.stem}")\ndef judge() -> None: ...\n')
    C.write_text('NAME = "mill.c"\n@rule(NAME)\ndef judge() -> None: ...\n')
    monkeypatch.setattr(unwritten, "schema_at", lambda use: None)
    monkeypatch.setattr(unwritten, "settle", lambda: None)
    judge = Unwritten(tmp_path / "private")

    def call(*names: str, errors: dict[Path, str] | None = None, refuses: Path | None = None) -> tuple[list[Path], Any]:
        given: list[Path] = []

        def compile(file: Path, base: Path, module: Path, lines: bool) -> None:
            work = judge.project / "target/try"
            work = work if os.access(work, os.W_OK) else judge.private
            assert (base, module, lines) == (work / file.stem, work / f"{file.stem}.wasm", False)
            if file == refuses:
                raise SchemaError("no dictionaries")

        def load(use: Path, files: list[Path], validate: object, load: object) -> Any:
            assert (validate, load) == (judge.validate, judge.load)
            given.extend(files)
            # Judge loads the whole folder, also what nobody asked it to check.
            return SimpleNamespace(errors=dict(errors or {}), rules=dict.fromkeys((A, B, C), "loaded"), compile=compile)

        monkeypatch.setattr(unwritten.folder, "Folder", load)
        return given, judge.checked(Path("."), list(names))

    return call


@pytest.mark.parametrize(
    ("names", "files"),
    [
        ([], [A, B, C]),
        (["mill.b"], [B]),
        (["rules/b.py", "mill.a", "mill.b"], [A, B]),
        (["mill.a", "mill.c"], [A, B, C]),  # No literal id says which file this is.
    ],
)
def test_only_the_files_asked_for(judged: Any, names: list[str], files: list[Path]) -> None:
    given, left = judged(*names)
    assert given == files and list(left.rules) == files


def test_a_refusal_leaves_the_neighbours(judged: Any) -> None:
    _, left = judged(errors={A: "bad type"}, refuses=B)
    assert left.errors == {A: "bad type", B: "no dictionaries"} and list(left.rules) == [C]


def test_unfit_settings_stop_the_command(judged: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*args: object) -> None:
        raise SchemaError("no module named mypy")

    monkeypatch.setattr(unwritten.folder, "Folder", broken)
    with pytest.raises(SchemaError, match="mypy"):
        Unwritten(Path("private")).checked(Path("."), [])


def test_build_elsewhere_if_the_checkout_is_read_only(judged: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "access", lambda *_: False)
    assert list(judged()[1].rules) == [A, B, C]


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Unwritten:
    """Two rules in a folder below the project, and a helper beside it."""
    root = tmp_path / "project"
    (root / "mill/rules").mkdir(parents=True)
    monkeypatch.chdir(root)
    for file in ("shared.py", "mill/kinds.py", "mill/schema.toml", "mill/rules/a.py", "mill/rules/b.py"):
        Path(file).write_text(f"{file}\n")
    (tmp_path / "private").mkdir()
    return Unwritten(tmp_path / "private")


@pytest.mark.parametrize(("statuses", "edits"), [([0], False), ([1], True), ([0, 0], True), ([0, 1], True)])
def test_type_check_what_ruff_would_leave(
    project: Unwritten, monkeypatch: pytest.MonkeyPatch, statuses: list[int], edits: bool
) -> None:
    files = [Path("mill/rules/a.py"), Path("mill/rules/b.py")]
    calls = []

    def validate(given: list[Path], ruff: Any, shadows: tuple[str, ...] | list[str] = ()) -> int:
        assert given == files
        if not calls:
            # Ruff also hands back what it leaves as it was.
            ruff.texts = {files[0]: b"new" if edits else files[0].read_bytes(), files[1]: files[1].read_bytes()}
        else:
            assert ruff(["ruff"], given).returncode == 0
        calls.append(list(shadows))
        return statuses[len(calls) - 1]

    monkeypatch.setattr(build, "_validate", validate)
    assert project.validate(files) == statuses[-1] and len(calls) == len(statuses)
    assert project.texts == ({files[0]: b"new"} if len(calls) == 2 else {}) and not calls[0]
    if len(calls) == 2:
        flag, source, shadow = calls[1]
        assert (flag, source, Path(shadow).read_bytes()) == ("--shadow-file", str(files[0]), b"new")
        # A later text of the same size must not look unchanged, even within this second.
        assert int(Path(shadow).stat().st_mtime) == zlib.crc32(b"new")


def test_load_from_a_private_copy(project: Unwritten, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Path] = []
    monkeypatch.setattr(unwritten.Use, "collect", lambda *_: seen.append(Path.cwd()))
    project.load(Path("mill"), {})
    assert seen == [project.project]
    project.texts = {Path("mill/rules/a.py"): b"new"}
    project.load(Path("mill"), {})
    assert seen[1] == project.private / "project" == Path.cwd()
    texts = [Path(file).read_text() for file in ("mill/rules/a.py", "mill/rules/b.py", "mill/schema.toml", "shared.py")]
    assert texts == ["new", "mill/rules/b.py\n", "mill/schema.toml\n", "shared.py\n"]
    # The loader and the compiler name modules by their real path below the current folder.
    for file in ("mill/kinds.py", "mill/rules/a.py", "mill/rules/b.py"):
        assert Path(file).resolve().is_relative_to(Path.cwd())
    assert (project.project / "mill/rules/a.py").read_text() == "mill/rules/a.py\n"
    assert project.named(f"{Path.cwd()}/mill/rules/a.py:1: bad") == f"{project.project}/mill/rules/a.py:1: bad"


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
        raise SchemaError(f"{judge.private}/project/a.py: bad")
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
    checked = SimpleNamespace(errors={A: "a.py:1: bad type"}, rules={B: rule(B)})
    monkeypatch.setattr(Unwritten, "checked", lambda *_: checked)
    monkeypatch.setattr(checking, "check", lambda _, one: ["Lid: 1 expected"] if one.file == A else [])
    given = Namespace(use=Path("."), rule=names, structured=False, issues=[])
    assert command._check(given) == 1
    refused = "FAILS mill.a: 1 examples\n      Lid: 1 expected\n      a.py:1: bad type\n"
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
    monkeypatch.setattr(checking, "check", lambda *_: [])
    assert command._check(Namespace(use=Path("."), rule=["mill.a"], structured=False, issues=[])) == 1
    assert "not checked" in capsys.readouterr().out
