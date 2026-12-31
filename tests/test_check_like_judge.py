"""How check uses the judge's own checker. No type checker, compiler or build runs here."""

from argparse import Namespace
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from loxodrome.rules import build, command
from loxodrome.rules.errors import SchemaError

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
    monkeypatch.setattr(build, "schema_at", lambda use: None)

    def call(*names: str, errors: dict[Path, str] | None = None, refuses: Path | None = None) -> tuple[list[Path], Any]:
        given: list[Path] = []

        def compile(file: Path, base: Path, module: Path, lines: bool) -> None:
            assert (base, module, lines) == (Path("target/try", file.stem), Path(f"target/try/{file.stem}.wasm"), False)
            if file == refuses:
                raise SchemaError("no dictionaries")

        def load(use: Path, files: list[Path], validate: object) -> Any:
            assert validate is build._validate_twice
            given.extend(files)
            # Judge loads the whole folder, also what nobody asked it to check.
            return SimpleNamespace(errors=dict(errors or {}), rules=dict.fromkeys((A, B, C), "loaded"), compile=compile)

        monkeypatch.setattr(build.folder, "Folder", load)
        return given, build.checked(Path("."), list(names))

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

    monkeypatch.setattr(build.folder, "Folder", broken)
    with pytest.raises(SchemaError, match="mypy"):
        build.checked(Path("."), [])


@pytest.mark.parametrize(
    ("statuses", "edits", "calls"),
    [([0], False, 1), ([1], True, 1), ([0, 0], True, 2), ([0, 1], True, 2)],
)
def test_type_check_what_ruff_leaves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, statuses: list[int], edits: bool, calls: int
) -> None:
    file = tmp_path / "a.py"
    file.write_text("import os\n")
    answers = iter(statuses)

    def validate(files: list[Path]) -> int:
        if edits:
            file.write_text("")
        return next(answers)

    monkeypatch.setattr(build, "_validate", spy := Mock(side_effect=validate))
    assert build._validate_twice([file]) == statuses[-1] and spy.call_count == calls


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
    monkeypatch.setattr(
        build, "checked", lambda *_: SimpleNamespace(errors={A: "a.py:1: bad type"}, rules={B: rule(B)})
    )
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
    monkeypatch.setattr(build, "checked", lambda *_: SimpleNamespace(errors={}, rules={}))
    monkeypatch.setattr(checking, "check", lambda *_: [])
    assert command._check(Namespace(use=Path("."), rule=["mill.a"], structured=False, issues=[])) == 1
    assert "not checked" in capsys.readouterr().out
