"""Count actual compiler calls while changing one input at a time."""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from threading import Barrier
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
        # As in a new process, which loads the compiler that is there.
        monkeypatch.setattr(inputs, "_BEGAN", time.time_ns())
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


@pytest.mark.parametrize("name", ["rules/swing_room.py", "words.py", "schema.toml"])
def test_python_edit_that_is_undone_during_the_build(shed: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    from loxodrome.rules import command, core

    compiled = core.command

    def undone(what: str, args: list[str]) -> int:
        status = compiled(what, args)
        if what == "compile":
            text = (shed / name).read_text()
            (shed / name).write_text("other")
            (shed / name).write_text(text)
        return status

    monkeypatch.setattr(core, "command", undone)
    assert command.run(["compile", str(shed)], "text", "--text") == 1
    assert not (Path("target/try") / shed / "swing_room.wasm").exists()
    monkeypatch.setattr(core, "command", compiled)
    assert command.run(["compile", str(shed)], "text", "--text") == 0


def test_python_compiler_replaced_after_it_was_loaded(shed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import command, inputs

    monkeypatch.setattr(inputs, "_BEGAN", 0)
    # The running compiler is no longer the one that the key would name.
    assert command.run(["compile", str(shed)], "text", "--text") == 1


class Checkout:
    """A park with two rules. Make only writes what Cargo and Node leave behind, and lists the calls."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, language: str) -> None:
        from loxodrome.rules import build

        self.rule = Path(f"park/rules/post_clear.{language}")
        self.other = self.rule.with_stem("post_near")
        self.helper = Path(f"park/words.{language}")
        self.nested = Path(f"park/distances/length.{language}")
        self.module = Path("target/try/park/post_clear.wasm")
        self.calls: list[str] = []
        self.tools: dict[str, str] = {}
        self.kinds = ""
        #: What happens while Make is running.
        self.during: Callable[[], object] = lambda: None
        crate = f"park/lib.rs park/say.rs park/build.rs park/words.rs {self.nested} {self.rule} {self.other}"
        self.lists = {
            "target/debug/park-says.d": f"{crate} shed/src/lib.rs rust/src/lib.rs",
            "target/wasm32-unknown-unknown/rule/park.d": f"{crate} rust/src/lib.rs",
            "target/wasm32-unknown-unknown/rule/park_measures.d": "park/measures/lib.rs park/depth.txt",
            "target/debug/lox-schema.d": "schema/src/layout.rs schema/src/engine.toml engine/src/lib.rs digest/src/lib.rs",
            "target/debug/lox-compile.d": "compiler/src/tree.rs digest/src/lib.rs",
        }
        monkeypatch.setattr(build, "_make", self.make)
        monkeypatch.setattr(build, "schema_at", lambda _: SimpleNamespace(layout="{}"))
        monkeypatch.setattr(subprocess, "check_output", lambda args, **_: self.tools.get(" ".join(args[:3]), "1"))

    def make(self, target: str, *variables: str) -> None:
        if target.startswith("node_modules/"):
            self.calls.append("pnpm")
            self.change(Path("node_modules/typescript/package.json"))
            Path("node_modules/.pnpm").mkdir(exist_ok=True)
            shutil.copy("pnpm-lock.yaml", "node_modules/.pnpm/lock.yaml")
            return
        for name, files in self.lists.items():
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text(f"{name}: {files}")
        args = dict(value.split("=", 1) for value in variables)
        self.kinds = args.get("LOX_KINDS", "")
        if target == "own-measures":
            self.calls.append(target)
            Path(args["measures_out"]).write_bytes(b"measures")
            return
        file = Path(args["rule"])
        self.calls.append(file.name)
        prefix = Path(args["trying"]) / file.stem
        prefix.with_suffix(".wasm").write_bytes(b"module")
        if file.suffix == ".ts":
            prefix.with_suffix(".imports").write_text(json.dumps([str(self.helper), str(self.nested)]))
        self.during()
        if file.read_text() == "broken":
            prefix.with_suffix(".wasm").write_bytes(b"partial")
            raise subprocess.CalledProcessError(1, "make")

    def compile(self, *expected: Path | str, status: int = 0) -> None:
        from loxodrome.rules import command

        self.calls.clear()
        assert command.run(["compile", "--make", "park"], "text", "--text") == status
        assert self.calls == [path if isinstance(path, str) else path.name for path in expected]

    def change(self, path: Path) -> None:
        """Even a save that keeps length and modification time must count."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("B" if path.exists() and path.read_text() == "A" else "A")
        os.utime(path, (1, 1))


@pytest.fixture(params=["rs", "ts"])
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> Checkout:
    monkeypatch.chdir(tmp_path)
    made = Checkout(monkeypatch, request.param)
    for path in ("pnpm-lock.yaml", "node_modules/typescript/package.json", "park/schema.toml"):
        made.change(Path(path))
    for path in (made.rule, made.other, made.helper, made.nested):
        made.change(path)
    made.make("node_modules/.modules.yaml", "-B")
    return made


def test_checkout_build_inputs(checkout: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import command, core

    rule, other, module = checkout.rule, checkout.other, checkout.module
    change, compile_folder = checkout.change, checkout.compile

    def judge(expected: list[Path], status: int = 0) -> None:
        loaded = []

        def host(name: str, args: list[str], sources: dict[str, str], stopped: list[object]) -> int:
            assert name == "judge"
            loaded.extend(Path(p) for p in args if p in sources)
            return int(bool(stopped))

        monkeypatch.setattr(core, "command", host)
        checkout.calls.clear()
        assert command.run(["judge", "--make", "park", "--profile", "park/profile.toml"], "text", "--text") == status
        assert loaded == [module.with_stem(path.stem) for path in expected]
        assert checkout.calls == ([rule.name] if status else [])

    shared = ["Makefile", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "park/budgets.toml"]
    shared += ["schema/src/layout.rs", "schema/src/engine.toml", "engine/src/lib.rs", "digest/src/lib.rs"]
    shared += ["schema/Cargo.toml", "engine/Cargo.toml", "digest/Cargo.toml"]
    if rule.suffix == ".rs":
        shared += ["park/lib.rs", "park/say.rs", "park/build.rs", "park/Cargo.toml", "rust/src/lib.rs"]
        shared += ["shed/src/lib.rs", "shed/Cargo.toml", "shed/build.rs"]
    else:
        shared += ["typescript/build.mjs", "typescript/rules.ts", "tsconfig.json", "package.json"]
        shared += ["node_modules/typescript/package.json", "compiler/src/tree.rs", "compiler/Cargo.toml"]
    for path in (rule.with_suffix(".toml"), *map(Path, shared)):
        change(path)
    both = [rule, other]
    compile_folder(*both)
    compile_folder()
    layout = module.parent / "schema.json"
    os.utime(layout, (1, 1))
    change(Path("park/data/map.json"))
    change(Path("park/profile.toml"))
    judge(both)
    assert layout.stat().st_mtime == 1
    for path in (rule, rule.with_suffix(".toml"), module, module.with_suffix(".cache")):
        change(path)
        compile_folder(rule)
        compile_folder()
    for path in (checkout.helper, checkout.nested, *map(Path, shared)):
        before = checkout.kinds
        change(path)
        compile_folder(*both)
        if rule.suffix == ".rs" and path == checkout.helper:
            # Cargo still uses timestamps for rerun-if-changed in build scripts.
            assert checkout.kinds != before
    for name in ["cargo --version", "rustc -vV", "node --version"][: 2 if rule.suffix == ".rs" else 3]:
        checkout.tools[name] = "2"
        compile_folder(*both)
    before = checkout.kinds
    with Path("park/schema.toml").open("a") as out:
        out.write("\n# Posts\n")
    compile_folder(*both)
    if rule.suffix == ".rs":
        assert checkout.kinds != before
    change(Path("park/measures/sand.wasm"))
    compile_folder(*both)
    checkout.during = lambda: rule.write_text("new save")
    change(rule)
    compile_folder(rule, status=1)
    checkout.during = lambda: None
    compile_folder(rule)
    compile_folder()
    rule.write_text("broken")
    judge([other], status=1)
    compile_folder(rule, status=1)
    assert module.read_bytes() == b"module"
    rule.write_text("fixed")
    compile_folder(rule)


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_rust_rules_that_reach_each_other(checkout: Checkout) -> None:
    rule, other, helper = checkout.rule, checkout.other, checkout.helper
    checkout.compile(rule, other)
    for text in ("pub use crate::rules::post_near::examples;", "fn posts() -> usize { crate::rules::all().len() }"):
        helper.write_text(text)
        checkout.compile(rule, other)
        checkout.change(other)
        checkout.compile(rule, other)
    checkout.change(helper)
    checkout.compile(rule, other)
    rule.write_text("pub use super::post_near::examples;")
    checkout.compile(rule)
    checkout.change(other)
    checkout.compile(rule, other)


@pytest.mark.parametrize("checkout", ["ts"], indirect=True)
def test_typescript_lists_and_packages(checkout: Checkout) -> None:
    rule, other = checkout.rule, checkout.other
    checkout.compile(rule, other)
    checkout.module.with_suffix(".imports").write_text("incomplete")
    checkout.compile(rule)
    # Make would miss a lock file with an old timestamp. The install must not look like an edit during the build.
    Path("pnpm-lock.yaml").write_text("another TypeScript")
    os.utime("pnpm-lock.yaml", (1, 1))
    checkout.compile("pnpm", rule, other)
    checkout.compile()


def test_settings_and_variables_of_the_tools(checkout: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
    both = [checkout.rule, checkout.other]
    checkout.compile(*both)
    monkeypatch.setenv("CARGO_BUILD_RUSTFLAGS", "-Copt-level=1")
    checkout.compile(*both)
    # Cargo says what it read in the home of the user and in the folders above.
    checkout.tools["cargo -Zunstable-options config"] = "{profile: rule}"
    checkout.compile(*both)
    checkout.compile()


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
@pytest.mark.parametrize("file", ["park/words.rs", "shed/src/lib.rs", "park/build.rs"])
def test_a_variable_that_rust_sources_read(checkout: Checkout, monkeypatch: pytest.MonkeyPatch, file: str) -> None:
    Path(file).parent.mkdir(parents=True, exist_ok=True)
    Path(file).write_text('const SEATS: Option<&str> = option_env!("SEATS");')
    both = [checkout.rule, checkout.other]
    checkout.compile(*both)
    monkeypatch.setenv("SWINGS", "1")
    checkout.compile()
    for seats in ("1", "2"):
        monkeypatch.setenv("SEATS", seats)
        checkout.compile(*both)
    monkeypatch.delenv("SEATS")
    checkout.compile(*both)
    checkout.compile()


def test_an_edit_that_is_undone_during_the_build(checkout: Checkout) -> None:
    def undone(path: Path) -> None:
        # The compiler can have read the text in between.
        text = path.read_text()
        path.write_text("other")
        path.write_text(text)
        os.utime(path, (1, 1))

    checkout.change(Path("digest/src/lib.rs"))
    for path in (checkout.rule, checkout.helper, Path("digest/src/lib.rs")):
        checkout.during = partial(undone, path)
        # Nothing but the finished build names the helper, also not in the first one.
        shutil.rmtree("target", ignore_errors=True)
        checkout.compile(checkout.rule, checkout.other, status=1)
    checkout.during = lambda: None
    checkout.compile(checkout.rule, checkout.other)


def test_settings_that_go_during_the_build(checkout: Checkout) -> None:
    beside = checkout.rule.with_suffix(".toml")
    beside.write_text("min_room_mm = 1200")
    checkout.during = lambda: beside.unlink(missing_ok=True)
    checkout.compile(checkout.rule, checkout.other, status=1)
    checkout.compile(checkout.rule)


def test_measurements(checkout: Checkout) -> None:
    measures = Path("park/measures")
    measures.mkdir()
    (measures / "Cargo.toml").write_text('[package]\nname = "park-measures"')
    for path in (measures / "lib.rs", Path("park/depth.txt"), Path("digest/src/lib.rs")):
        checkout.change(path)
    checkout.compile("own-measures", checkout.rule, checkout.other)
    checkout.compile()
    # A text that they include can lie anywhere.
    for path in (measures / "lib.rs", Path("park/depth.txt")):
        checkout.change(path)
        checkout.compile("own-measures")
        checkout.compile()
    (measures / "park-measures.wasm").write_bytes(b"older")
    checkout.compile("own-measures")
    checkout.change(Path("digest/src/lib.rs"))
    checkout.compile("own-measures", checkout.rule, checkout.other)


def test_two_builds_at_once(checkout: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cargo leaves the modules of all rules of a crate in the same file."""
    from loxodrome.rules import build, folder

    shared = Path("target/last.wasm")
    checkout.module.parent.mkdir(parents=True)
    started = Barrier(2)

    def make(target: str, *variables: str) -> None:
        args = dict(value.split("=", 1) for value in variables)
        rule = Path(args["rule"])
        checkout.make(target, *variables)
        shared.write_text(rule.stem)
        time.sleep(0.05)
        shutil.copy(shared, Path(args["trying"], rule.stem).with_suffix(".wasm"))

    def compile_rule(rule: Path) -> bytes:
        module = checkout.module.with_stem(rule.stem)
        cache = folder.Cache(Path("park"))
        started.wait()
        build._foreign(cache, "foreign", rule, module.with_suffix(""), module)
        return module.read_bytes()

    monkeypatch.setattr(build, "_make", make)
    with ThreadPoolExecutor() as pool:
        assert list(pool.map(compile_rule, [checkout.rule, checkout.other])) == [b"post_clear", b"post_near"]


def test_make_gets_only_its_own_variables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cargo must write where the recipe looks. Otherwise the recipe takes an older module."""
    from loxodrome.rules import build

    (tmp_path / "Makefile").write_text("foreign:\n\t@echo '$(CARGO_TARGET_DIR) $(explain)' > said\n")
    monkeypatch.setenv("CARGO_TARGET_DIR", "elsewhere")
    shown = subprocess.check_output(["make", "-n", "page/engine.wasm"], text=True)
    assert "cp elsewhere/wasm32-unknown-unknown/small/" in shown
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MAKEFLAGS", "-- explain=1")
    build._make("foreign")
    assert Path("said").read_text() == "target \n"


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_names_in_the_lists_of_cargo(checkout: Checkout) -> None:
    checkout.lists["target/debug/park-says.d"] += " Ana's\\ shed/lib.rs"
    checkout.compile(checkout.rule, checkout.other)
    checkout.change(Path("Ana's shed/lib.rs"))
    checkout.compile(checkout.rule, checkout.other)
    checkout.compile()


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


@pytest.mark.skipif(not Path("node_modules/typescript").is_dir(), reason="needs pnpm install")
def test_typescript_records_project_and_library_inputs(tmp_path: Path) -> None:
    from loxodrome.rules.load import printed

    shutil.copytree(PARK, tmp_path / PARK)
    shutil.copytree("typescript", tmp_path / "typescript")
    shutil.copy("package.json", tmp_path)
    shutil.copy("tsconfig.json", tmp_path / "strict.json")
    (tmp_path / "tsconfig.json").write_text('{"extends": "./strict"}')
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
    # Its `paths` choose the library.
    assert "strict.json" in paths
    assert not any("swing_room" in path and path.endswith(".json") for path in paths)
    assert any(path.endswith("/lib.es5.d.ts") for path in paths)
