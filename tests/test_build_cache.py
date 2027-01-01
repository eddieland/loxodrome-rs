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
        crate = (
            f"park/lib.rs park/say.rs park/build.rs park/words.rs {self.nested} {self.rule} {self.other} shed/build.rs"
        )
        self.lists = {
            "target/debug/park-says.d": f"{crate} shed/src/lib.rs rust/src/lib.rs",
            "target/wasm32-unknown-unknown/rule/park.d": f"{crate} rust/src/lib.rs",
            "target/wasm32-unknown-unknown/rule/park_measures.d": "park/measures/lib.rs park/depth.txt",
            "target/debug/lox-schema.d": "schema/src/layout.rs schema/src/engine.toml engine/src/lib.rs digest/src/lib.rs",
            "target/debug/lox-compile.d": "compiler/src/tree.rs digest/src/lib.rs",
        }
        #: What rustc says of `env!`, and what the build script of each crate prints.
        self.compiled = ""
        self.printed = dict.fromkeys(("park", "shed"), "cargo::rerun-if-env-changed=LOX_KINDS\n")
        for name in " ".join(self.lists.values()).split():
            self.change(Path(name))
        # The workspace takes in each file that no package holds.
        self.change(Path("Cargo.toml"))
        for crate in self.printed:
            Path(crate, "Cargo.toml").write_text(f'[package]\nname = "{crate}"\n# A')
        Path("park/lib.rs").write_text("loxodrome_rules::rules!(post_clear, post_near);\n// LOX_KINDS A")
        Path("park/say.rs").write_text("loxodrome_rules::say(&park::rules::all())\n// LOX_KINDS A")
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
        for crate, text in self.printed.items():
            for folder in ("run", "out"):
                Path("target/debug/build", crate, "1f", folder).mkdir(parents=True, exist_ok=True)
            Path("target/debug/build", crate, "1f/run/stdout").write_text(text)
            Path("target/debug/build", crate, f"1f/out/{crate}.d").write_text(self.compiled)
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

    def compile(self, *expected: Path | str, status: int = 0, use: Path = Path("park")) -> None:
        from loxodrome.rules import command

        self.calls.clear()
        assert command.run(["compile", "--make", str(use)], "text", "--text") == status
        assert self.calls == [path if isinstance(path, str) else path.name for path in expected]

    def change(self, path: Path) -> None:
        """Even a save that keeps length and modification time must count."""
        path.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text() if path.exists() else ""
        path.write_text(text[:-1] + "B" if text.endswith("A") else text[:-1] + "A" if text else "# LOX_KINDS A")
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
    helper.write_text("")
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
@pytest.mark.parametrize("asked", ["# env-dep:SEATS", "# env-dep:SEATS=2", "cargo::rerun-if-env-changed=SEATS"])
def test_a_variable_that_the_crate_asks_for(checkout: Checkout, monkeypatch: pytest.MonkeyPatch, asked: str) -> None:
    if asked.startswith("#"):
        checkout.compiled = asked
    else:
        # The source need not hold the name.
        Path("park/build.rs").write_text('std::env::var(format!("{kind}S"))\n// LOX_KINDS')
        checkout.printed["park"] += asked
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


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_a_build_script_that_reads_the_rules(checkout: Checkout) -> None:
    both = [checkout.rule, checkout.other]
    for path in both:
        checkout.printed["park"] += f"cargo::rerun-if-changed=rules/{path.name}\n"
    checkout.compile(*both)
    before = checkout.kinds
    checkout.change(checkout.other)
    checkout.compile(*both)
    # Cargo would look at the time alone.
    assert checkout.kinds != before
    checkout.compile()


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
@pytest.mark.parametrize("name", ["seat-count.rs", "sizes.inc.rs", "sizes.rs"])
def test_a_helper_among_the_rules(checkout: Checkout, name: str) -> None:
    helper = checkout.rule.with_name(name)
    checkout.change(helper)
    checkout.lists["target/debug/park-says.d"] += f" {helper}"
    checkout.compile(checkout.rule, use=checkout.rule)
    checkout.change(helper)
    checkout.compile(checkout.rule, use=checkout.rule)
    checkout.compile(use=checkout.rule)


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
@pytest.mark.parametrize("folder", ["park/linked", "elsewhere"])
@pytest.mark.parametrize(
    "text",
    ["pub use crate::rules::post_near::examples;", 'include!(concat!("../park/rules/post", "_near.rs"));'],
)
def test_a_helper_anywhere_that_names_a_rule(checkout: Checkout, folder: str, text: str) -> None:
    Path("elsewhere").mkdir()
    Path("park/linked").symlink_to("../elsewhere")
    Path("elsewhere/helper.rs").write_text(text)
    checkout.lists["target/debug/park-says.d"] += f" {folder}/helper.rs"
    both = [checkout.rule, checkout.other]
    checkout.compile(*both)
    checkout.change(checkout.other)
    checkout.compile(*both)
    checkout.compile()


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
@pytest.mark.parametrize("text", ["impl Seats for Length {}", "#[seats]", "seats! {}", "#![macro_use]"])
def test_a_rule_that_can_change_the_others_unnamed(checkout: Checkout, text: str) -> None:
    both = [checkout.rule, checkout.other]
    checkout.compile(*both)
    checkout.other.write_text(text)
    checkout.compile(*both)
    checkout.other.write_text("if seats != 2 { vec![1] }")
    checkout.compile(*both)
    checkout.change(checkout.other)
    checkout.compile(checkout.other)


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
@pytest.mark.parametrize(
    "unknown", ["no list", "folder", "no output", "no package", "cut short", "no contents", "no variable"]
)
def test_what_cannot_be_known_is_built_each_time(checkout: Checkout, unknown: str) -> None:
    both = [checkout.rule, checkout.other]
    checkout.compile(*both)
    if unknown == "no list":
        # With build.target Cargo writes it beside the program for that target.
        del checkout.lists["target/debug/park-says.d"]
    elif unknown == "folder":
        checkout.lists["target/debug/park-says.d"] += " park/data"
        Path("park/data").mkdir()
    elif unknown == "no output":
        shutil.rmtree("target/debug/build")
        del checkout.printed["park"]
    elif unknown == "no package":
        Path("Cargo.toml").unlink()
    elif unknown == "cut short":
        checkout.during = Path("target/debug/build/park/1f/run/stdout").unlink
    elif unknown == "no contents":
        checkout.printed["park"] = "cargo::rerun-if-changed=words.rs"
    else:
        Path("park/build.rs").write_text("std::env::var(names::SEATS)\n// LOX_KINDS")
    checkout.change(Path("park/words.rs"))
    checkout.compile(*both)
    checkout.compile(*both)


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_a_new_build_script(checkout: Checkout) -> None:
    both = [checkout.rule, checkout.other]
    Path("rust/Cargo.toml").write_text('[package]\nname = "rust"')
    checkout.compile(*both)
    checkout.change(Path("rust/build.rs"))
    checkout.printed["rust"] = checkout.printed["park"]
    checkout.compile(*both)
    checkout.compile()


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_the_build_script_runs_again_for_what_only_it_reads(checkout: Checkout) -> None:
    """Cargo would compare times, and a file copied with its own can be older."""
    both = [checkout.rule, checkout.other]
    checkout.lists["target/debug/park-says.d"] += " shed/seats.txt"
    checkout.change(Path("shed/seats.txt"))
    checkout.compile(*both)
    checkout.change(checkout.rule)
    checkout.compile(checkout.rule)
    before = checkout.kinds
    checkout.change(checkout.rule)
    checkout.compile(checkout.rule)
    # Otherwise each edit would build the crate twice.
    assert checkout.kinds == before
    checkout.change(Path("shed/seats.txt"))
    checkout.compile(*both)
    assert checkout.kinds != before


def test_a_program_that_the_settings_name(checkout: Checkout) -> None:
    both = [checkout.rule, checkout.other]
    wrapper = Path("wrapper")
    wrapper.write_text("A")
    wrapper.chmod(0o755)
    checkout.tools["cargo -Zunstable-options config"] = json.dumps({"build": {"rustc": str(wrapper.resolve())}})
    checkout.compile(*both)
    checkout.change(wrapper)
    checkout.compile(*both)
    checkout.compile()


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_texts_that_name_rules_join_none(checkout: Checkout) -> None:
    both = [checkout.rule, checkout.other]
    Path("park/schema.toml").write_text('about = "all of these, also post_near"')
    Path("park/rules.md").write_text("all, post_clear, post_near")
    Path("park/words.rs").write_text('#![doc = include_str!("rules.md")]')
    checkout.lists["target/debug/park-says.d"] += " park/schema.toml park/rules.md"
    checkout.other.write_text("let heights = |all: [f64; 3]| all.map(metres);")
    checkout.compile(*both)
    checkout.change(checkout.rule)
    checkout.compile(checkout.rule)
    # The same file as code can reach them.
    Path("park/words.rs").write_text('#![doc = include_str!("rules.md")]\ninclude!("rules.md");')
    checkout.compile(*both)
    checkout.change(checkout.rule)
    checkout.compile(*both)


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_an_editor_locks_a_rule(checkout: Checkout) -> None:
    checkout.compile(checkout.rule, checkout.other)
    checkout.rule.with_name(f".#{checkout.rule.name}").symlink_to("somebody@park.1234:1")
    checkout.compile()
    checkout.change(checkout.rule)
    checkout.compile(checkout.rule)


def test_a_toolchain_that_is_not_there(checkout: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import build, command

    def refuse(status: int) -> Callable[..., str]:
        def run(*args: object, **_: object) -> str:
            raise subprocess.CalledProcessError(status, "cargo")

        return run

    monkeypatch.setattr(subprocess, "check_output", refuse(101))
    # Make says what Cargo said, and has a status of its own.
    monkeypatch.setattr(build, "_make", refuse(2))
    assert command.run(["compile", "--make", str(checkout.rule)], "text", "--text") == 2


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


@pytest.mark.parametrize("checkout", ["rs"], indirect=True)
def test_another_rule_that_changes_during_the_build(checkout: Checkout) -> None:
    def undone() -> None:
        text = checkout.other.read_text()
        checkout.other.write_text("impl Seats for Length {}")
        checkout.other.write_text(text)

    rule = checkout.rule
    checkout.during = undone
    # It is no input, so this is no reason to stop. But it could reach the rule for a moment, so build once more.
    checkout.compile(rule, use=rule)
    checkout.compile(rule, use=rule)
    checkout.during = lambda: None
    checkout.compile(rule, use=rule)
    checkout.change(checkout.other)
    checkout.compile(use=rule)


def test_settings_that_go_during_the_build(checkout: Checkout) -> None:
    beside = checkout.rule.with_suffix(".toml")
    beside.write_text("min_room_mm = 1200")
    checkout.during = lambda: beside.unlink(missing_ok=True)
    checkout.compile(checkout.rule, checkout.other, status=1)
    checkout.compile(checkout.rule)


def test_measurements(checkout: Checkout) -> None:
    measures = Path("park/measures")
    measures.mkdir(exist_ok=True)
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


@pytest.mark.parametrize("setting", ['dep-info-basedir = "."', 'build-dir = "built"'])
def test_what_cargo_says_of_its_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str) -> None:
    """A setting above the checkout can name the sources from elsewhere, or put the generated ones there."""
    from loxodrome.rules import build

    checkout = tmp_path / "checkout"
    (checkout / "src").mkdir(parents=True)
    shutil.copy("rust-toolchain.toml", checkout)
    (checkout / "Cargo.toml").write_text('[package]\nname = "swing"\nedition = "2024"\n[workspace]\n')
    (checkout / "build.rs").write_text("""fn main() {
  println!("cargo::rerun-if-env-changed=LOX_KINDS");
  println!("cargo::rerun-if-env-changed={}_SEATS", "SWING");
  println!("cargo::rerun-if-changed=src/seats.txt");
  let folder = std::env::var("OUT_DIR").unwrap();
  std::fs::write(folder + "/kinds.rs", "const SEATS: u8 = 2;").unwrap();
}""")
    (checkout / "src/seats.txt").write_text("2")
    (checkout / "src/main.rs").write_text("""include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
fn main() { println!("{SEATS}{:?}", option_env!("SWINGS")); }""")
    (checkout / "Makefile").write_text("foreign:\n\tcargo build -q\n")
    (tmp_path / ".cargo").mkdir()
    (tmp_path / ".cargo/config.toml").write_text(f"[build]\n{setting}")
    monkeypatch.chdir(checkout)
    build._make("foreign")
    listed = build._listed([Path("target/debug/swing.d")])
    assert listed
    assert {str(path) for path in listed.files} == {"Cargo.toml", "build.rs", "src/main.rs", "src/seats.txt"}
    assert {"SWING_SEATS", "SWINGS"} <= listed.variables
    assert listed.scripted == {Path("src/seats.txt")}


def test_one_cargo_invocation_for_a_typescript_edit(tmp_path: Path) -> None:
    shutil.copy("Makefile", tmp_path)
    for path in ("pnpm-lock.yaml", "node_modules/.modules.yaml", "park/rules/post_clear.ts"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).touch()
    (tmp_path / "target/tools").mkdir(parents=True)
    (tmp_path / "target/try/park").mkdir(parents=True)
    for tool in ("cargo", "node", "target/tools/lox-schema", "target/tools/lox-compile"):
        script = tmp_path / tool
        script.write_text('#!/bin/sh\necho "${0##*/} $*" >> calls\n')
        script.chmod(0o755)
    subprocess.run(
        ["make", "-s", "foreign", "rule=park/rules/post_clear.ts"],
        cwd=tmp_path,
        env=dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}"),
        check=True,
    )
    calls = (tmp_path / "calls").read_text().splitlines()
    # A setting can send the programs for another target elsewhere, and leave older ones in target/debug.
    [build] = [line for line in calls if line.startswith("cargo ")]
    assert " --artifact-dir target/tools " in build
    assert [" ".join(line.split()[:2]) for line in calls if line.startswith("lox-schema ")] == [
        f"lox-schema {step}" for step in ("typescript", "layout", "python", "fill", "times")
    ]
    assert calls[-1].startswith("lox-compile ")


@pytest.mark.skipif(not Path("node_modules/typescript").is_dir(), reason="needs pnpm install")
@pytest.mark.parametrize("package", [False, True])
def test_typescript_records_project_and_library_inputs(tmp_path: Path, package: bool) -> None:
    from loxodrome.rules.load import printed

    shutil.copytree(PARK, tmp_path / PARK)
    shutil.copytree("typescript", tmp_path / "typescript")
    shutil.copy("package.json", tmp_path)
    (tmp_path / "shared").mkdir()
    settings = json.loads(Path("tsconfig.json").read_text())
    settings["compilerOptions"]["paths"] = {"loxodrome/rules": ["../typescript/rules.ts"]}
    (tmp_path / "shared/strict.json").write_text(json.dumps(settings))
    (tmp_path / "shared/package.json").write_text('{"name": "shared"}')
    strict = "shared/strict" if package else "./shared/strict"
    (tmp_path / "tsconfig.json").write_text(json.dumps({"extends": strict}))
    (tmp_path / "node_modules").mkdir()
    for path in Path("node_modules").iterdir():
        (tmp_path / "node_modules" / path.name).symlink_to(path.resolve())
    # The lock file does not hold what stands in a package of the checkout.
    (tmp_path / "node_modules/shared").symlink_to(tmp_path / "shared")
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
    assert {"tsconfig.json", "shared/strict.json", "shared/package.json"} <= set(paths)
    assert not any("swing_room" in path and path.endswith(".json") for path in paths)
    assert any(path.endswith("/lib.es5.d.ts") for path in paths)
