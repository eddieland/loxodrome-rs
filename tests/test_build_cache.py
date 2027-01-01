"""Count actual compiler calls while changing one input at a time."""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

PARK = Path("example/playground")


@pytest.fixture
def shed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path]:
    """Keep the real imports and compiler. No external type checkers, formatters or clock waits."""
    from loxodrome.rules import build, unwritten

    folder = Path("shed")
    (tmp_path / folder / "rules").mkdir(parents=True)
    for name in ("schema.toml", "words.py", "rules/swing_room.py", "rules/swing_room.toml"):
        (tmp_path / folder / name).write_text((PARK / name).read_text().replace("example.playground.", "shed."))
    shutil.copy("example/data/playground.json", tmp_path / "map.json")
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(build, "_validate", lambda *args: 0)
    monkeypatch.setattr(unwritten, "settle", lambda: None)
    try:
        yield folder
    finally:
        for name in list(sys.modules):
            if name == "shed" or name.startswith("shed."):
                del sys.modules[name]


def test_check_judge_and_single_file_share_python_build(shed: Path, capfd: pytest.CaptureFixture[str]) -> None:
    from loxodrome.rules import command

    def run(*args: str, status: int = 0) -> dict[str, Any]:
        assert command.run(list(args), "json", "--json") == status
        report: dict[str, Any] = json.loads(capfd.readouterr().out)
        return report

    run("check", str(shed))
    module = Path("target/try") / shed / "swing_room.wasm"
    os.utime(module, (1, 1))
    run("judge", str(shed), "--map", "map.json", status=4)
    assert module.stat().st_mtime == 1
    assert run("compile", str(shed / "rules/swing_room.py"))["reused"] == 1
    assert module.stat().st_mtime == 1
    # Even an edit that leaves the generated layout identical changes the schema input.
    with (shed / "schema.toml").open("a") as out:
        out.write("\n# Seats\n")
    assert run("compile", str(shed))["reused"] == 0


def test_python_compiler_and_tools(shed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome import _loxodrome_rs
    from loxodrome.rules import command, inputs

    versions = {"mypy": "1", "ruff": "1"}
    monkeypatch.setattr(inputs, "version", versions.__getitem__)
    compiler = Path("compiler.so")
    compiler.write_bytes(b"first")
    monkeypatch.setattr(_loxodrome_rs, "__file__", str(compiler))
    module = Path("target/try") / shed / "swing_room.wasm"

    def rebuild() -> None:
        assert command.run(["compile", str(shed)], "text", "--text") == 0
        assert module.stat().st_mtime != 1
        os.utime(module, (1, 1))
        assert command.run(["compile", str(shed)], "text", "--text") == 0
        assert module.stat().st_mtime == 1

    rebuild()
    for tool in versions:
        versions[tool] = "2"
        rebuild()
    compiler.write_bytes(b"other")
    rebuild()
    for name in ("rules/swing_room.py", "rules/swing_room.toml", "words.py"):
        with (shed / name).open("a") as out:
            out.write("\n# Seats\n")
        rebuild()


def _depfiles() -> None:
    for path in (Path("target/debug/park-says.d"), Path("target/wasm32-unknown-unknown/rule/park.d")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("park: park/lib.rs park/rules/post_clear.rs park/rules/post_near.rs shed/src/lib.rs")


@pytest.mark.parametrize("language", ["rs", "ts"])
def test_checkout_build_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str) -> None:
    from loxodrome.rules import build, command

    monkeypatch.chdir(tmp_path)
    _depfiles()
    park = Path("park")
    rule = park / f"rules/post_clear.{language}"
    other = rule.with_stem("post_near")
    helper = park / f"words.{language}"
    nested = park / f"distances/length.{language}"
    module = Path("target/try/park/post_clear.wasm")
    calls: list[str] = []
    tools: dict[str, str] = {}
    kinds = ""

    def make(target: str, *variables: str) -> None:
        nonlocal kinds
        args = dict(value.split("=", 1) for value in variables)
        file = Path(args["rule"])
        calls.append(file.name)
        kinds = args.get("LOX_KINDS", "")
        prefix = Path(args.get("trying", module.parent)) / file.stem
        prefix.with_suffix(".wasm").write_bytes(b"module")
        if file.suffix == ".ts":
            prefix.with_suffix(".imports").write_text(json.dumps([str(helper), str(nested)]))
        if file.read_text() == "editing":
            file.write_text("new save")
        if file.read_text() == "broken":
            prefix.with_suffix(".wasm").write_bytes(b"partial")
            raise subprocess.CalledProcessError(1, "make")

    def tool(args: list[str], **kwargs: object) -> str:
        return tools.get(args[0], "1")

    monkeypatch.setattr(build, "_make", make)
    monkeypatch.setattr(build, "schema_at", lambda _: SimpleNamespace(layout="{}"))
    monkeypatch.setattr(subprocess, "check_output", tool)

    def compile_folder(expected: list[Path], status: int = 0) -> None:
        calls.clear()
        assert command.run(["compile", "--make", "park"], "text", "--text") == status
        assert calls == [path.name for path in expected]

    def judge(expected: list[Path], status: int = 0) -> None:
        loaded = []

        def host(name: str, args: list[str], sources: dict[str, str], stopped: list[object]) -> int:
            assert name == "judge"
            loaded.extend(Path(p) for p in args if p in sources)
            return int(bool(stopped))

        monkeypatch.setattr(build.core, "command", host)
        calls.clear()
        assert command.run(["judge", "--make", "park", "--profile", "park/profile.toml"], "text", "--text") == status
        assert loaded == [module.with_stem(path.stem) for path in expected]
        assert calls == ([rule.name] if status else [])

    def change(path: Path) -> None:
        # Even a save that keeps length and modification time must count.
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("B" if path.exists() and path.read_text() == "A" else "A")
        os.utime(path, (1, 1))

    shared = [
        "Makefile",
        "Cargo.toml",
        "Cargo.lock",
        "rust-toolchain.toml",
        "schema/src/layout.rs",
        "schema/src/engine.toml",
        "engine/src/lib.rs",
        "digest/src/lib.rs",
        "park/budgets.toml",
    ]
    if language == "rs":
        shared.extend(
            [
                "park/lib.rs",
                "park/say.rs",
                "park/build.rs",
                "park/Cargo.toml",
                "rust/src/lib.rs",
                "shed/src/lib.rs",
                "shed/Cargo.toml",
                "shed/build.rs",
            ]
        )
    else:
        shared.extend(
            [
                "typescript/build.mjs",
                "typescript/rules.ts",
                "tsconfig.json",
                "package.json",
                "pnpm-lock.yaml",
                "node_modules/typescript/package.json",
                "compiler/src/tree.rs",
            ]
        )
    for path in (rule, other, helper, nested, rule.with_suffix(".toml"), *map(Path, shared)):
        change(path)
    schema = park / "schema.toml"
    change(schema)
    both = [rule, other]
    compile_folder(both)
    compile_folder([])
    layout = module.parent / "schema.json"
    os.utime(layout, (1, 1))
    change(park / "data/map.json")
    change(park / "profile.toml")
    judge(both)
    assert layout.stat().st_mtime == 1
    for path in (rule, rule.with_suffix(".toml"), module, module.with_suffix(".cache")):
        change(path)
        compile_folder([rule])
        compile_folder([])
    for path in (helper, nested, *map(Path, shared)):
        before = kinds
        change(path)
        compile_folder(both)
        if language == "rs" and path == helper:
            # Cargo still uses timestamps for rerun-if-changed in build scripts.
            assert kinds != before
    for name in ["cargo", "rustc", "clippy-driver"] if language == "rs" else ["node"]:
        tools[name] = "2"
        compile_folder(both)
    before = kinds
    with schema.open("a") as out:
        out.write("\n# Posts\n")
    compile_folder(both)
    if language == "rs":
        assert kinds != before
    change(park / "measures/sand.wasm")
    compile_folder(both)
    if language == "rs":
        helper.write_text("pub use crate::rules::post_near::examples;")
        compile_folder(both)
        change(other)
        compile_folder(both)
        change(helper)
        compile_folder(both)
        rule.write_text("pub use super::post_near::examples;")
        compile_folder([rule])
        change(other)
        compile_folder(both)
    else:
        module.with_suffix(".imports").write_text("incomplete")
        compile_folder([rule])
    rule.write_text("editing")
    compile_folder([rule], status=1)
    compile_folder([rule])
    compile_folder([])
    rule.write_text("broken")
    judge([other], status=1)
    compile_folder([rule], status=1)
    assert module.read_bytes() == b"module"
    rule.write_text("fixed")
    compile_folder([rule])


def test_make_reuses_the_measurements_until_their_source_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from loxodrome.rules import build, command

    monkeypatch.chdir(tmp_path)
    _depfiles()
    park = Path("park")
    (park / "rules").mkdir(parents=True)
    (park / "rules/post_near.rs").touch()
    (park / "schema.toml").touch()
    measures = park / "measures"
    measures.mkdir()
    (measures / "Cargo.toml").write_text('[package]\nname = "park-measures"')
    source = measures / "lib.rs"
    source.write_text("sand")
    calls: list[str] = []

    def make(target: str, *variables: str) -> None:
        args = dict(value.split("=", 1) for value in variables)
        calls.append(target)
        if target == "own-measures":
            Path(args.get("measures_out", measures / "park-measures.wasm")).write_bytes(source.read_bytes())
        else:
            (Path(args["trying"]) / "post_near.wasm").write_text("module")

    monkeypatch.setattr(build, "_make", make)
    monkeypatch.setattr(build, "schema_at", lambda _: SimpleNamespace(layout="{}"))
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: "1")
    for expected in (["own-measures", "foreign"], [], ["own-measures", "foreign"]):
        calls.clear()
        assert command.run(["compile", "--make", "park"], "text", "--text") == 0
        assert calls == expected
        if not expected:
            source.write_text("sand and rope")


def test_one_cargo_invocation_for_a_typescript_edit(tmp_path: Path) -> None:
    shutil.copy("Makefile", tmp_path)
    for path in ("pnpm-lock.yaml", "node_modules/.modules.yaml", "park/rules/post_clear.ts"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).touch()
    (tmp_path / "target/debug").mkdir(parents=True)
    (tmp_path / "target/try/park").mkdir(parents=True)
    for tool in ("cargo", "node", "target/debug/lox-schema", "target/debug/lox-compile"):
        script = tmp_path / tool
        script.write_text('#!/bin/sh\necho "${0##*/} $1" >> calls\n')
        script.chmod(0o755)
    subprocess.run(
        ["make", "-s", "foreign", "rule=park/rules/post_clear.ts"],
        cwd=tmp_path,
        env=dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}"),
        check=True,
    )
    calls = (tmp_path / "calls").read_text().splitlines()
    assert [line for line in calls if line.startswith("cargo ")] == ["cargo build"]
    assert [line for line in calls if line.startswith("lox-schema ")] == [
        f"lox-schema {step}" for step in ("typescript", "layout", "python", "fill", "times")
    ]
    assert calls[-1].startswith("lox-compile ")


def test_python_edit_runs_both_ruff_steps_without_starting_two_interpreters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from loxodrome.rules import build

    monkeypatch.chdir(tmp_path)
    rule = Path("post_clear.py")
    rule.touch()
    calls: list[list[str]] = []

    def run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)
    assert build._validate([rule]) == 0
    mypy, formatter, lint = calls
    assert "mypy" in mypy and "format" in formatter and "--fix" in lint
    assert Path(formatter[0]).name == Path(lint[0]).name == "ruff"


@pytest.mark.skipif(not Path("node_modules/typescript").is_dir(), reason="needs pnpm install")
def test_typescript_records_project_and_library_inputs(tmp_path: Path) -> None:
    from loxodrome.rules.load import printed

    shutil.copytree(PARK, tmp_path / PARK)
    shutil.copytree("typescript", tmp_path / "typescript")
    for path in ("tsconfig.json", "package.json"):
        shutil.copy(path, tmp_path)
    (tmp_path / "node_modules").symlink_to(Path("node_modules").resolve())
    schema = PARK / "schema.toml"
    (tmp_path / PARK / "kinds.ts").write_text(printed("typescript", schema))
    (tmp_path / "schema.json").write_text(printed("layout", schema))
    subprocess.run(
        ["node", "typescript/build.mjs", "schema.json", PARK, PARK / "rules/swing_room.ts", "swing_room"],
        cwd=tmp_path,
        check=True,
    )
    paths = json.loads((tmp_path / "swing_room.imports").read_text())
    assert "example/playground/words.ts" in paths
    assert "typescript/rules.ts" in paths
    assert any(path.endswith("/lib.es5.d.ts") for path in paths)


def test_cargo_sees_an_edit_with_an_old_timestamp(tmp_path: Path) -> None:
    """The compiler of Python rules comes from Cargo too."""
    for name in (".cargo/config.toml", "rust-toolchain.toml"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copy(name, tmp_path / name)
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "swing"\nedition = "2024"\n[workspace]\n')
    source = tmp_path / "src/main.rs"
    source.parent.mkdir()
    for seats in "23":
        source.write_text(f'fn main() {{ print!("{seats}"); }}')
        os.utime(source, (1, 1))
        env = {k: v for k, v in os.environ.items() if not k.startswith("CARGO_TARGET")}
        assert subprocess.check_output(["cargo", "run", "-q"], cwd=tmp_path, env=env, text=True) == seats
