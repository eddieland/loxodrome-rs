"""Only a complete, unchanged compiler input can skip a build."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from loxodrome.rules.watch_build import Compiler
from loxodrome.rules.watch_inputs import Inputs
from loxodrome.rules.watch_python import Python, _closed
from loxodrome.rules.watch_rust import Rust, _Open, _stock

from tests.test_watch import MAP, PARK, RULE, SETTINGS, limit, park
from tests.test_watch_edits import _compare, _watch


@pytest.mark.parametrize(
    "expression",
    [
        'EXAMPLES = [open("/path").read()]',
        'EXAMPLES = [Example(str(__import__("time").time()), [])]',
        "from plants import revision",
        "def make(): return 2",
        "VERSION = (lambda: 2)()",
    ],
)
def test_open_python(expression: str) -> None:
    assert _closed(RULE.read_bytes() + b"\n" + expression.encode(), PARK)


def test_annotation_code_cannot_enter_template() -> None:
    assert not _closed(RULE.read_bytes(), PARK)
    for annotation in ["\"open('file')\"", 'open("file")', 'Post = open("file")']:
        assert _closed(RULE.read_bytes().replace(b"post: Post", f"post: {annotation}".encode()), PARK)


@pytest.mark.skipif(
    sys.platform != "linux" or sys.version_info < (3, 11), reason="isolated worker uses safe path and fork"
)
def test_module_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "project"
    park(root)
    monkeypatch.chdir(root)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.setattr(sys, "path", [sys.path[0]])
    work = tmp_path / "work"
    work.mkdir()
    compiler = Compiler(work, RULE)
    calls = []
    run = Python.run

    def invoked(self: Python, where: Path, file: Path) -> bool:
        calls.append(file)
        return run(self, where, file)

    monkeypatch.setattr(Python, "run", invoked)
    try:
        first = compiler.build(True)
        MAP.write_bytes(MAP.read_bytes() + b" ")
        assert compiler.build(True) == first
        assert calls == [RULE]
        previous = SETTINGS.read_bytes()
        SETTINGS.write_text(limit(1234))
        assert compiler.build(True) != first
        SETTINGS.write_bytes(previous)
        assert compiler.build(True) == first
        assert len(calls) == 3
        # An extra measurement is a different module input, even if it
        # has no effect on lowering this particular judge.
        directory = PARK / "measures"
        directory.mkdir()
        extra = directory / "other.wasm"
        extra.write_bytes(first.wasm)
        assert compiler.build(True).measures == (first.wasm,)
        assert len(calls) == 4
    finally:
        compiler.close()


def test_outside_read_then_restore(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "project"
    outside = tmp_path / "trees"
    outside.write_text("5")
    with _watch(root, RULE) as proc:
        original, _ = _compare(root, proc, "initial")
        source = root / RULE
        source.write_text(RULE.read_text() + f"\nEXAMPLES = EXAMPLES[:int(open({str(outside)!r}).read())]\n")
        assert len(_compare(root, proc, "outside read")[0]["examples"]) == 5
        stamp = outside.stat()
        outside.write_text("7")
        os.utime(outside, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        changed, _ = _compare(root, proc, "outside change")
        assert len(changed["examples"]) == 7
        source.write_bytes(RULE.read_bytes())
        assert _compare(root, proc, "restore")[0]["judge"] == original["judge"]
    assert "Python build reuse off" in capfd.readouterr().err


def test_tool_replacement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    park(tmp_path)
    monkeypatch.chdir(tmp_path)
    binary = tmp_path / "tool"
    binary.write_bytes(b"tool")
    inputs = Inputs(tmp_path / "work", [RULE, MAP])
    try:
        inputs.guard({binary})
        inputs.poll()
        next_file = binary.with_name("new")
        next_file.write_bytes(b"edit")
        previous = binary.stat()
        os.utime(next_file, ns=(previous.st_atime_ns, previous.st_mtime_ns))
        next_file.replace(binary)
        inputs.poll()
        assert inputs.restart
    finally:
        inputs.close()


@pytest.mark.skipif(sys.platform != "linux" or sys.version_info < (3, 11), reason="pinned Cargo workspace")
def test_rust_untracked_build_script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / PARK
    folder.mkdir(parents=True)
    (folder / "build.rs").write_text('fn main() { std::fs::read("untracked").unwrap(); }')
    monkeypatch.chdir(tmp_path)
    for name in ("Cargo.lock", "rust-toolchain.toml"):
        Path(name).touch()
    with pytest.raises(_Open):
        _stock(PARK, tmp_path)


def test_rust_guest_inherits_rule_profile(tmp_path: Path) -> None:
    rust = Rust()
    with patch.object(rust, "_start") as start:
        start.return_value.wait.return_value = 0
        rust._compile(tmp_path, tmp_path / "target", PARK / "rules/post_clear.rs")
    (guest,) = [call.args for call in start.call_args_list if "--target" in call.args[0]]
    command, _, env = guest
    assert command[command.index("--profile") + 1] == "rule"
    assert command.count("--crate-type") == 1
    assert command[command.index("--crate-type") + 1] == "cdylib"
    assert {k: v for k, v in env.items() if k.startswith("CARGO_PROFILE_RULE_")} == {
        "CARGO_PROFILE_RULE_TRIM_PATHS": "all"
    }
    assert "RUSTFLAGS" not in env


@pytest.mark.skipif(sys.platform != "linux" or sys.version_info < (3, 11), reason="pinned Cargo workspace")
def test_rust_wrapper_must_be_executable_in_the_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules.watch_rust import _files

    wrapper = Path("rust/guest-rustc.sh")
    for file in (Path("Cargo.toml"), Path("Cargo.lock"), Path("rust-toolchain.toml"), wrapper):
        (tmp_path / file.parent).mkdir(exist_ok=True)
        (tmp_path / file).write_bytes(file.read_bytes())
    monkeypatch.chdir(tmp_path)
    wrapper.chmod(0o600)
    with pytest.raises(_Open, match="non-executable"):
        _files(PARK)
    target = wrapper.rename("other.sh")
    target.chmod(0o700)
    wrapper.symlink_to(target.absolute())
    with pytest.raises(_Open, match="linked"):
        _files(PARK)


def test_rust_external_dep_info(tmp_path: Path) -> None:
    good, changed = "a" * 64, "b" * 64
    target = tmp_path / "target"
    file = Path("park/rules/clear.rs")
    sources = {file: b"1", Path("park/helper.rs"): b"2", Path("park/lib.rs"): b"4"}
    library = f"# checksum:blake3={good} file_len:1 park/lib.rs\n"
    fixed = {Path("park/say.rs"): b"3"}
    for profile in ("debug", "wasm32-unknown-unknown/rule"):
        crate = target / profile / "build/park/key/out"
        crate.mkdir(parents=True)
        (crate / "park.d").write_text(library + f"# checksum:blake3={good} file_len:1 {file}\n")
    native = target / "debug/build/park/key/out"
    (native / "park_says.d").write_text(f"# checksum:blake3={good} file_len:1 park/say.rs\n")
    Rust._dependencies(tmp_path, target, file, sources, fixed, True)
    deps = target / "debug/build/dependency/extra/out"
    deps.mkdir(parents=True)
    (deps / "library.d").write_text(f"# checksum:blake3={good} file_len:1 ../outside.rs\n")
    with pytest.raises(_Open, match="outside compiler read"):
        Rust._dependencies(tmp_path, target, file, sources, fixed, True)
    valid = (native / "park.d").read_text()
    for invalid in [valid.replace(good, "abc"), valid.replace("file_len:1", "file_len:9"), valid + valid]:
        (native / "park.d").write_text(invalid)
        with pytest.raises(_Open):
            Rust._dependencies(tmp_path, target, file, sources, fixed, False)
    for path in (file, Path("park/helper.rs")):
        (native / "park.d").write_text(library + f"# checksum:blake3={changed} file_len:1 {path}\n")
        with pytest.raises(_Open, match="different native"):
            Rust._dependencies(tmp_path, target, file, sources, fixed, False)


@pytest.mark.parametrize("shadow", ["tests.py", "tests/park/rules.py", "tests/park/rules/post_clear/__init__.py"])
def test_package_shadows(tmp_path: Path, shadow: str) -> None:
    with _watch(tmp_path, RULE) as proc:
        _compare(tmp_path, proc, "clean namespace")
        alternate = tmp_path / shadow
        alternate.parent.mkdir(parents=True, exist_ok=True)
        alternate.write_text("REVISION = 7\n")
        (tmp_path / MAP).write_bytes(MAP.read_bytes() + b" ")
        assert "error" in _compare(tmp_path, proc, "shadowing module")[0]["build"]
        alternate.unlink()
        (tmp_path / MAP).write_bytes(MAP.read_bytes())
        assert _compare(tmp_path, proc, "restore namespace")[0]["judge"]["findings"]


@pytest.mark.skipif(sys.version_info < (3, 11), reason="safe path option")
@pytest.mark.parametrize("shadow", ["typing.py", "loxodrome/__init__.py"])
def test_checkout_cannot_replace_the_compiler(tmp_path: Path, shadow: str) -> None:
    with _watch(tmp_path, RULE) as proc:
        original, _ = _compare(tmp_path, proc, "start")
        alternate = tmp_path / shadow
        alternate.parent.mkdir(parents=True, exist_ok=True)
        alternate.write_text("REVISION = 7\n")
        (tmp_path / MAP).write_bytes(MAP.read_bytes() + b" ")
        assert _compare(tmp_path, proc, "local module")[0]["examples"] == original["examples"]


def test_schema_error_path(tmp_path: Path) -> None:
    with _watch(tmp_path, RULE) as proc:
        _compare(tmp_path, proc, "start")
        (tmp_path / PARK / "schema.toml").write_text("[broken")
        failure, _ = _compare(tmp_path, proc, "syntax error")
        assert "tests/park/schema.toml" in failure["build"]["error"]


@pytest.mark.parametrize(
    "tool", ["sitecustomize.py", "usercustomize.py", "startup.pth", "linked.py", "loxodrome/__init__.py"]
)
def test_installed_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool: str) -> None:
    from types import ModuleType

    root = tmp_path / "project"
    park(root)
    monkeypatch.chdir(root)
    site = tmp_path / "site-packages"
    site.mkdir()
    monkeypatch.setattr(sys, "path", ["bin", str(site)])
    file = site / tool
    file.parent.mkdir(exist_ok=True)
    if tool == "linked.py":
        outside = tmp_path / "compiler.py"
        outside.write_text("revision = 1")
        file.symlink_to(outside)
        module = ModuleType("compiler")
        module.__file__ = str(file)
        monkeypatch.setitem(sys.modules, "compiler", module)
    inputs = Inputs(tmp_path / "work", [RULE, MAP])
    try:
        inputs.poll()
        file.write_text("revision = 2")
        inputs.poll()
        assert inputs.restart
    finally:
        inputs.close()


@pytest.mark.parametrize("nested", [False, True])
def test_linked_tool_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nested: bool) -> None:
    root = tmp_path / "project"
    park(root)
    monkeypatch.chdir(root)
    binary = tmp_path / "installed" / "version"
    binary.parent.mkdir()
    binary.write_bytes(b"one")
    cache = tmp_path / "cache"
    if nested:
        cache.mkdir()
        (cache / "link").symlink_to(binary.parent)
    else:
        cache.symlink_to(binary.parent)
    inputs = Inputs(tmp_path / "work", [RULE, MAP])
    try:
        inputs.guard({cache})
        inputs.poll()
        binary.write_bytes(b"two")
        inputs.poll()
        assert inputs.restart
    finally:
        inputs.close()


@pytest.mark.skipif(sys.version_info < (3, 11), reason="uses tomllib")
def test_changed_schema_emitter(tmp_path: Path) -> None:
    from loxodrome.rules.watch_rust import _files, _workspace

    fixed, _ = _files(PARK)
    emitter = Path("schema/src/rust.rs")
    fixed[emitter] += b'\nfn radius() { std::fs::read("radius").unwrap(); }\n'
    with pytest.raises(_Open, match="generator"):
        _workspace(tmp_path, PARK, fixed)
    assert not list(tmp_path.iterdir())


def test_replace_venv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "project"
    park(root)
    monkeypatch.chdir(root)
    env, replacement = root / ".venv", tmp_path / "replacement"
    for folder in (env, replacement):
        (folder / "bin").mkdir(parents=True)
        (folder / "bin/tool").write_text(folder.name)
    monitor = Inputs(tmp_path / "work", [RULE, MAP])
    try:
        monitor.guard({env / "bin/tool"})
        monitor.poll()
        assert not monitor.restart
        env.rename(tmp_path / "previous")
        replacement.rename(env)
        monitor.poll()
        assert monitor.restart
    finally:
        monitor.close()
