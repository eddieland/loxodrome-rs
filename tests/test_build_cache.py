"""Count actual compiler calls while changing one input at a time."""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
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
    """The real recipes, Cargo and Node on a park of one rule. The tools of this repository only copy what they get."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> None:
        from loxodrome.rules import build
        from loxodrome.rules.load import printed

        monkeypatch.setattr(build, "schema_at", lambda _: SimpleNamespace(layout="{}"))
        root = tmp_path / "checkout"
        for name in ("Makefile", "rust-toolchain.toml", ".cargo/config.toml", "tsconfig.json"):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(name, root / name)
        schema = PARK / "schema.toml"
        kinds = {what: printed(what, schema) for what in ("layout", "python", "typescript")}
        monkeypatch.chdir(root)
        monkeypatch.setenv("CARGO_HOME", str(tmp_path / "cargo"))
        monkeypatch.setenv("LOX_TEST_SEATS", "2")
        package = '[package]\nname = "{}"\nedition = "2024"\n'
        self.write("park/schema.toml", (Path(__file__).parents[1] / schema).read_text())
        for what, text in kinds.items():
            self.write(f"park/{what}.txt", text)
        for name, source in (("loxodrome-schema", SCHEMA), ("loxodrome-compiler", COMPILER)):
            tool = "lox-schema" if source is SCHEMA else "lox-compile"
            self.write(f"{name}/Cargo.toml", package.format(name) + f'[[bin]]\nname = "{tool}"\npath = "main.rs"\n')
            self.write(f"{name}/main.rs", source)
        self.write("loxodrome-rules/Cargo.toml", package.format("loxodrome-rules") + "[features]\nexplain = []\n")
        self.write(
            "loxodrome-rules/src/lib.rs",
            'pub const SEATS: i32 = if cfg!(feature = "explain") { 3 } else { 2 };\n'
            "#[macro_export]\nmacro_rules! rules { ($($name:ident),*) => { $(pub mod $name;)* } }",
        )
        self.write(
            "park/Cargo.toml",
            package.format("park")
            + '[lib]\npath = "lib.rs"\ncrate-type = ["rlib"]\n[[bin]]\nname = "park-says"\npath = "say.rs"\n'
            + '[dependencies]\nloxodrome-rules = { path = "../loxodrome-rules" }\n'
            + files.pop("depends", ""),
        )
        self.write("park/say.rs", "fn main() {}")
        self.write("park/lib.rs", RULE.replace("SEATS", files.pop("seats", "loxodrome_rules::SEATS")))
        self.write("park/rules/post_clear.rs", "")
        self.write(
            "Cargo.toml",
            '[workspace]\nresolver = "3"\nmembers = ["park", "loxodrome-*"]\n'
            '[profile.rule]\ninherits = "release"\npanic = "abort"\n',
        )
        for name, text in files.items():
            self.write(name, text)

    def write(self, name: str, text: str) -> None:
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def build(self, suffix: str = "rs") -> bytes:
        from loxodrome.rules import command

        if not Path("Cargo.lock").exists():
            subprocess.run(["cargo", "generate-lockfile", "-q"], check=True)
        assert command.run(["compile", "--make", f"park/rules/post_clear.{suffix}"], "text", "--text") == 0
        return Path("target/try/park/post_clear.wasm").read_bytes()


SCHEMA = """fn main() {
  let args: Vec<String> = std::env::args().collect();
  let read = |file: &str| std::fs::read_to_string(file).unwrap();
  match &*args[1] {
    "measures" => drop(std::fs::copy(&args[4], &args[5]).unwrap()),
    "finish" | "finish-lines" => drop(std::fs::copy(&args[5], &args[6]).unwrap()),
    "fill" => print!("{}", read(&args[3])),
    "times" => print!("1"),
    what => print!("{}", read(&args[2].replace("schema.toml", &format!("{what}.txt")))),
  }
}"""
COMPILER = """fn main() {
  let args: Vec<String> = std::env::args().collect();
  std::fs::write(&args[4], std::fs::read_to_string(&args[3]).unwrap()).unwrap();
}"""
RULE = """#![allow(unused)]
#[cfg(target_arch = "wasm32")]
#[unsafe(export_name = "judge.post_clear")]
extern "C" fn judge() -> i32 { SEATS }
"""


BENCH = '[package]\nname = "bench"\nedition = "2024"\n'
DEPENDS = 'bench = { path = "../../bench" }'
FROM_TEXT = ".as_bytes()[0] as i32"
WRAPPER = """#!/bin/sh
case "$*" in
  -vV*) rustc "$@" | sed 's/^commit-hash: .*/commit-hash: seats/' ;;
  *) exec rustc "$@" --cfg two ;;
esac
"""
#: The files of a park, the text that changes in one of them, and what stands there then.
CASES: dict[str, tuple[dict[str, str], str, str, str]] = {
    "the library of a crate lies outside its folder": (
        {
            "depends": DEPENDS,
            "seats": "bench::SEATS",
            "../bench/Cargo.toml": BENCH + '[lib]\npath = "../loose/lib.rs"\n[features]\ndefault = []\nmore = []',
            "../loose/lib.rs": 'pub const SEATS: i32 = if cfg!(feature = "more") { 3 } else { 2 };',
        },
        "../bench/Cargo.toml",
        "default = []",
        'default = ["more"]',
    ),
    "the workspace of an outside crate has the edition": (
        {
            "depends": DEPENDS,
            "seats": "bench::seats()",
            "../Cargo.toml": '[workspace]\nmembers = ["bench"]\nexclude = ["checkout"]\n'
            '[workspace.package]\nedition = "2018"',
            "../bench/Cargo.toml": BENCH.replace('edition = "2024"', "edition.workspace = true"),
            # An array gives references before 2021.
            "../bench/src/lib.rs": "#![allow(warnings)]\n"
            "pub fn seats() -> i32 { core::mem::size_of_val(&[1_u8].into_iter().next().unwrap()) as i32 }",
        },
        "../Cargo.toml",
        "2018",
        "2021",
    ),
    "a setting above the checkout names the compiler": (
        {
            "seats": "if cfg!(two) { 2 } else { 3 }",
            "../.cargo/config.toml": '[build]\nrustc = "tools/rustc"',
            "../tools/rustc": WRAPPER,
        },
        "../tools/rustc",
        WRAPPER,
        WRAPPER.replace("seats", "other").replace("two", "three"),
    ),
    "a macro joins the name of another rule": (
        {
            "park/lib.rs": "#![feature(macro_metavar_expr_concat)]\n#![allow(unused)]\n"
            "macro_rules! beside { ($name:ident) => { super::${concat(post_, $name)}::SEATS } }\n"
            "pub mod rules { loxodrome_rules::rules!(post_clear, post_near); }",
            "park/rules/post_clear.rs": RULE.replace("#![allow(unused)]\n", "").replace("SEATS", "beside!(near)"),
            "park/rules/post_near.rs": "pub const SEATS: i32 = 2;",
        },
        "park/rules/post_near.rs",
        "= 2",
        "= 3",
    ),
}


@pytest.mark.parametrize("case", CASES)
def test_cargo_looks_at_each_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """Nobody but Cargo knows what it read. So none of this is in a list of ours."""
    files, name, before, after = CASES[case]
    checkout = Checkout(tmp_path, monkeypatch, dict(files))
    for path in tmp_path.glob("tools/*"):
        path.chmod(0o755)
    first = checkout.build()
    os.utime("target/try/park/post_clear.wasm", (1, 1))
    assert checkout.build() == first
    # Nothing touches a module that stays the same.
    assert Path("target/try/park/post_clear.wasm").stat().st_mtime == 1
    text = Path(name).read_text()
    assert before in text
    Path(name).write_text(text.replace(before, after))
    assert checkout.build() != first


def test_cargo_looks_at_variables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A git dependency asks for one at build time. A build script indents the line that names the other."""
    files = {
        "depends": f'bench = {{ git = "{(tmp_path / "bench").as_uri()}" }}',
        "seats": f'bench::SEATS.unwrap(){FROM_TEXT} + 256 * env!("POSTS"){FROM_TEXT}',
        "../bench/Cargo.toml": BENCH,
        "../bench/src/lib.rs": 'pub const SEATS: Option<&str> = option_env!("LOX_TEST_SEATS");',
        "park/build.rs": """fn main() {
  println!("cargo::rerun-if-env-changed=LOX_KINDS");
  println!("cargo::rerun-if-env-changed=LOX_TEST_BEAM");
  println!("  cargo::rerun-if-env-changed=LOX_TEST_POSTS");
  println!("cargo::rustc-env=POSTS={}", std::env::var("LOX_TEST_POSTS").unwrap());
}""",
    }
    checkout = Checkout(tmp_path, monkeypatch, files)
    git = ["git", "-C", "../bench", "-c", "user.name=Ana", "-c", "user.email=ana@example.com"]
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "Two seats"]):
        subprocess.run([*git, *command], check=True)
    monkeypatch.setenv("LOX_TEST_POSTS", "4")
    first = checkout.build()
    monkeypatch.setenv("LOX_TEST_SEATS", "3")
    second = checkout.build()
    assert second != first
    monkeypatch.setenv("LOX_TEST_POSTS", "5")
    assert checkout.build() != second


def test_a_profile_does_not_take_the_build_for_explain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A variable of the shell is no option of ours."""
    from loxodrome.rules import build, command

    Checkout(tmp_path, monkeypatch, {"map.json": "{}"})
    subprocess.run(["cargo", "generate-lockfile", "-q"], check=True)
    monkeypatch.setattr(build, "_profile", lambda *args: 0)
    modules = []
    for explain in ("1", ""):
        monkeypatch.setenv("explain", explain)
        assert (
            command.run(["profile", "--make", "park/rules/post_clear.rs", "--map", "map.json"], "text", "--text") == 0
        )
        modules.append(Path("target/profile/park/post_clear.rs.wasm").read_bytes())
        shutil.rmtree("target/profile")
    assert modules[0] == modules[1]


PNPM = pytest.mark.skipif(not Path("node_modules/typescript").is_dir(), reason="needs pnpm install")


def typescript(files: dict[str, str]) -> dict[str, str]:
    """What the real build of these rules needs beside them."""
    return {
        **files,
        "park/words.ts": (PARK / "words.ts").read_text(),
        "pnpm-lock.yaml": "",
        "node_modules/.pnpm/lock.yaml": "",
        "node_modules/.modules.yaml": "",
    }


@PNPM
def test_a_typescript_rule_reads_a_variable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = Path.cwd()
    rule = (root / PARK / "rules/swing_room.ts").read_text()
    assert "Nobody counted the seats" in rule
    rule = rule.replace('"Nobody counted the seats"', "`Nobody counted ${process.env.LOX_TEST_SEATS}`")
    files = {"park/rules/post_clear.ts": "declare const process: { env: Record<string, string> };\n" + rule}
    checkout = Checkout(tmp_path, monkeypatch, typescript(files))
    for name in ("typescript", "node_modules/typescript"):
        Path(name).symlink_to((root / name).resolve())
    first = checkout.build("ts")
    assert b"Nobody counted 2" in first
    monkeypatch.setenv("LOX_TEST_SEATS", "3")
    assert b"Nobody counted 3" in checkout.build("ts")


def test_an_older_schema_for_the_build_script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cargo compares only the times of what a script reads."""
    script = (Path(PARK) / "build.rs").read_text()
    kinds = 'loxodrome_schema::print("rust", "schema.toml")?'
    assert kinds in script
    files = {"park/build.rs": script.replace(kinds, 'std::fs::read_to_string("schema.toml").unwrap()')}
    files["seats"] = 'include_str!(concat!(env!("OUT_DIR"), "/kinds.rs")).len() as i32'
    checkout = Checkout(tmp_path, monkeypatch, files)
    first = checkout.build()
    schema = Path("park/schema.toml")
    schema.write_text(
        schema.read_text()
        + '\n[kind.Gate]\nabout = "A way in."\nposts = { holds = "whole number", about = "On both sides." }\n'
    )
    os.utime(schema, (1, 1))
    assert checkout.build() != first


def test_a_rule_that_does_not_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import command

    says = 'fn main() { assert!(std::env::args().nth(1).unwrap() != "post_near", "no such post"); }'
    near = {"park/rules/post_near.rs": "", "park/say.rs": says}
    checkout = Checkout(tmp_path, monkeypatch, near)
    checkout.build()
    older = Path("target/try/park/post_near.wasm")
    older.write_bytes(b"older")
    Path("target/try/park/post_clear.wasm").unlink()
    assert command.run(["compile", "--make", "park"], "text", "--text") == 1
    assert Path("target/try/park/post_clear.wasm").is_file()
    assert command.run(["compile", "--make", "park/rules/post_near.rs"], "text", "--text") == 2
    Path("rust-toolchain.toml").write_text('[toolchain]\nchannel = "nobody-has-this"')
    assert command.run(["compile", "--make", "park/rules/post_clear.rs"], "text", "--text") == 2


@PNPM
def test_a_rule_that_does_not_compile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """The Rust rules of a folder are one crate, so they fail together. No other rule does."""
    from loxodrome.rules import command

    monkeypatch.setenv("CARGO_TERM_COLOR", "never")  # CI asks for colours.
    root = Path.cwd()
    rule = (PARK / "rules/swing_room.ts").read_text()
    lib = '#[path = "rules/post_near.rs"]\nmod post_near;\n' + RULE.replace("#![allow(unused)]\n", "")
    files = {
        "park/lib.rs": lib.replace("SEATS", "2"),
        "park/rules/post_near.rs": "",
        "park/rules/swing_bad.ts": rule + "\nexport const seats: number = 'two';\n",
        "park/rules/swing_good.ts": rule,
    }
    checkout = Checkout(tmp_path, monkeypatch, typescript(files))
    for name in ("typescript", "node_modules/typescript"):
        Path(name).symlink_to((root / name).resolve())
    checkout.build()
    # The program of the crate from the last build is no help now.
    checkout.write("park/rules/post_near.rs", "fn near() -> Lenght {}")
    capfd.readouterr()
    assert command.run(["compile", "--make", "park"], "text", "--text") == 1
    out, err = capfd.readouterr()
    assert "target/try/park/swing_good.wasm\n" in out and "(1 built, 0 reused, 3 set aside)" in out
    assert "--> park/rules/post_near.rs:1:14" in err and "park/rules/swing_bad.ts:" in err
    together = ". The Rust rules in park are one crate, so an error in one stops all"
    for name, why in {"post_clear.rs": together, "post_near.rs": together, "swing_bad.ts": ""}.items():
        assert f"park/rules/{name} did not build, see above{why}\n" in err


def test_measurements(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sag = '#[unsafe(export_name = "measure.sag")]\nextern "C" fn sag() -> i32 { include!("../../../depth.txt") }'
    manifest = '[package]\nname = "park-measures"\nedition = "2024"\n[lib]\npath = "lib.rs"\ncrate-type = ["cdylib"]'
    files = {"park/measures/Cargo.toml": manifest, "park/measures/lib.rs": sag, "../depth.txt": "2"}
    checkout = Checkout(tmp_path, monkeypatch, files)
    Path("Cargo.toml").write_text(Path("Cargo.toml").read_text().replace('"park"', '"park", "park/measures"'))
    checkout.build()
    module = Path("park/measures/park-measures.wasm")
    first = module.read_bytes()
    module.write_bytes(b"older")
    checkout.build()
    assert module.read_bytes() == first
    checkout.write("../depth.txt", "3")
    checkout.build()
    assert module.read_bytes() != first


@pytest.mark.parametrize(
    "suffix, calls", [("rs", ["cargo build", "cargo clippy", "cargo rustc"]), ("ts", ["cargo build", "node"])]
)
def test_a_folder_is_one_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str, calls: list[str]) -> None:
    from loxodrome.rules import command

    names = [f"post_{i}" for i in range(3)]
    files = {f"park/rules/{name}.{suffix}": "" for name in names}
    files |= {name: "" for name in ("pnpm-lock.yaml", "node_modules/.pnpm/lock.yaml", "node_modules/.modules.yaml")}
    Checkout(tmp_path, monkeypatch, files)
    Path("park/rules/post_clear.rs").unlink()
    Path("target/tools").mkdir(parents=True)
    for tool in ("cargo", "node", "rustc", "checkout/target/tools/lox-schema", "checkout/target/tools/park-says"):
        script = tmp_path / tool
        script.write_text(f'#!/bin/sh\necho "${{0##*/}} $*" >> {tmp_path}/calls\n')
        script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert command.run(["compile", "--make", "park"], "text", "--text") == 1
    said = [line for line in (tmp_path / "calls").read_text().splitlines() if line.startswith(("cargo", "node"))]
    assert len(said) == len(calls) and all(map(str.startswith, said, calls)), said
    if suffix == "ts":
        assert all(name in said[-1] for name in names)


def test_two_builds_at_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cargo leaves the rules of a crate in the same file, so nobody else may build until they are taken from it."""
    from loxodrome.rules import build, folder

    monkeypatch.chdir(tmp_path)
    shared = Path("target/last.wasm")
    shared.parent.mkdir()
    started = Barrier(2)

    def make(target: str, *variables: str) -> None:
        args = dict(value.split("=", 1) for value in variables if "=" in value)
        shared.write_text(args["rules"])
        time.sleep(0.05)
        shutil.copy(shared, Path(args["profiling"], f"{Path(args['rules']).name}.wasm"))

    def compile_rule(rule: Path) -> bytes:
        module = Path("target", f"{rule.stem}.wasm")
        started.wait()
        assert build._foreign(folder.Cache(Path("park")), "compile", {rule: module}, Path("target")) == {}
        return module.read_bytes()

    monkeypatch.setattr(build, "_make", make)
    monkeypatch.setattr(build, "_kinds", lambda _: "LOX_KINDS=")
    rules = [Path(f"park/rules/post_{name}.rs") for name in ("clear", "near")]
    with ThreadPoolExecutor() as pool:
        assert list(pool.map(compile_rule, rules)) == [str(rule).encode() for rule in rules]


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
