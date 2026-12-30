"""Folder commands share checks and never judge stale or ambiguous builds."""

import json
import os
import py_compile
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def garden(tmp_path: Path) -> Path:
    source = Path("example/playground")
    rules = tmp_path / "rules"
    rules.mkdir()
    for file in ("schema.toml", "words.py"):
        (tmp_path / file).write_text((source / file).read_text().replace("example.playground.", ""))
    (tmp_path / "map.json").write_bytes(Path("example/data/playground.json").read_bytes())
    for name in ("a", "b", "c"):
        text = (source / "rules/swing_room.py").read_text().replace("example.playground.", "")
        (rules / f"{name}.py").write_text(text.replace("swing.room", f"swing.{name}"))
        (rules / f"{name}.toml").write_bytes((source / "rules/swing_room.toml").read_bytes())
    return tmp_path


def run(path: Path, *args: str, code: int = 0) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=path, capture_output=True, text=True
    )
    assert result.returncode == code, (result.stderr, result.stdout)
    return result.stdout


@pytest.mark.parametrize("batch", [False, True])
def test_a_reader_keeps_the_previous_build(garden: Path, batch: bool) -> None:
    out = garden / "target/try"
    out.mkdir(parents=True)
    names = ["schema.json", "a.said.json", "a.wasm"]
    if batch:
        names.append("a.cache")
    # Keep the old files open across the rebuild. Truncating a shared file
    # changes what an existing reader sees, even if the write is very fast.
    with ExitStack() as stack:
        for name in names:
            (out / name).write_bytes(b"previous")
        readers = [stack.enter_context((out / name).open("rb")) for name in names]
        run(garden, "compile", "." if batch else "rules/a.py")
        for name, reader in zip(names, readers, strict=True):
            assert reader.read() == b"previous", name
            assert (out / name).read_bytes() not in (b"", b"previous")
    assert not list(out.glob("*.tmp"))


def test_rebuild_in_a_directory_that_takes_no_new_files(garden: Path) -> None:
    out = garden / "target/try"
    out.mkdir(parents=True)
    files = [out / name for name in ("schema.json", "a.said.json", "a.wasm")]
    for path in files:
        path.write_bytes(b"previous")
    out.chmod(0o555)
    try:
        run(garden, "compile", "rules/a.py")
    finally:
        out.chmod(0o755)
    for path in files:
        assert path.read_bytes() not in (b"", b"previous")


def test_rebuild_keeps_output_mode(garden: Path) -> None:
    module = garden / "a.wasm"
    module.write_bytes(b"previous")
    module.chmod(0o640)
    run(garden, "compile", "rules/a.py", "--out", "a.wasm")
    assert module.read_bytes().startswith(b"\0asm")
    assert module.stat().st_mode & 0o777 == 0o640


def test_rebuild_respects_read_only_output(garden: Path) -> None:
    module = garden / "a.wasm"
    module.write_bytes(b"previous")
    module.chmod(0o444)
    run(garden, "compile", "rules/a.py", "--out", "a.wasm", code=2)
    assert module.read_bytes() == b"previous"


def test_rebuild_follows_output_symlink(garden: Path) -> None:
    module = garden / "a.wasm"
    target = garden / "saved.wasm"
    target.write_bytes(b"previous")
    module.symlink_to(target.name)
    run(garden, "compile", "rules/a.py", "--out", "a.wasm")
    assert module.is_symlink()
    assert target.read_bytes().startswith(b"\0asm")


def test_rebuild(garden: Path) -> None:
    def build() -> str:
        return run(garden, "compile", ".", "--out", "out")

    assert "3 built" in build()
    assert "3 reused" in build()
    first = garden / "out/a.wasm"
    original = first.read_bytes()
    first.write_bytes(b"bad")
    assert "1 built, 2 reused" in build()
    assert first.read_bytes() == original
    for file in ("rules/b.py", "rules/c.toml", "words.py"):
        path = garden / file
        path.write_text(
            path.read_text().replace("apart.", "apart today.").replace("touch", "collide").replace("share,", "use,")
        )
        assert ("3 built" if file == "words.py" else "1 built, 2 reused") in build()


def test_bad_source(garden: Path) -> None:
    command = ["judge", ".", "--map", "map.json", "--json"]
    original = json.loads(run(garden, *command, code=4))
    bad = garden / "rules/b.py"
    bad.write_text("def incomplete(\n")
    built = run(garden, "compile", ".", "--out", "built", code=1)
    assert "2 built, 0 reused, 1 set aside" in built
    assert sorted(f.name for f in (garden / "built").glob("*.wasm")) == ["a.wasm", "c.wasm"]
    checked = run(garden, "check", ".", code=1)
    assert checked.splitlines()[1].startswith("FAILS rules/b.py:") and "swing.c" in checked
    for name in ("swing.c", "rules/b.py"):
        assert run(garden, "check", ".", name, code=2) == ""
    report = json.loads(run(garden, *command, code=1))
    assert list(report["builds"]) == ["swing.a", "swing.c"]
    assert report["stopped"][0]["file"] == "rules/b.py"
    for key in ("findings", "gaps"):
        assert report[key] == [item for item in original[key] if item["rule"] != "swing.b"]
    tried = json.loads(run(garden, "try", ".", "--json", code=1))
    assert [item["rule"]["id"] for item in tried["rules"]] == ["swing.a", "swing.c"]
    assert tried["stopped"][0]["file"] == "rules/b.py"
    (garden / "map.json").write_text("{")
    assert json.loads(run(garden, *command, code=3))["problems"][0]["fatal"]


def test_spill_with_a_broken_source(garden: Path) -> None:
    (garden / "rules/b.py").write_text("def incomplete(\n")
    command = ["judge", ".", "--map", "map.json", "--jobs", "2", "--record-passes", "--json"]
    report = json.loads(run(garden, *command, code=1))
    assert list(report["builds"]) == ["swing.a", "swing.c"]
    assert report["findings"] and report["passed"] and report["gaps"]
    assert [stop["file"] for stop in report["stopped"]] == ["rules/b.py"]

    command.extend(["--spill", "spill"])
    # A bad directory must still fail setup, even when the build was incomplete.
    assert run(garden, *command, code=2) == ""
    spill = garden / "spill"
    spill.mkdir()
    assert json.loads(run(garden, *command, code=1)) == report
    assert not list(spill.iterdir())
    (garden / "map.json").write_text("{")
    assert json.loads(run(garden, *command, code=3))["problems"][0]["fatal"]


def judge_both(garden: Path, code: int = 1) -> dict[str, Any]:
    command = ["judge", ".", "--map", "map.json", "--json", "--record-passes", "--jobs", "2"]
    (garden / "spill").mkdir(exist_ok=True)
    report: dict[str, Any] = json.loads(run(garden, *command, code=code))
    assert json.loads(run(garden, *command, "--spill", "spill", code=code)) == report
    return report


@pytest.mark.parametrize("failure", ["mypy", "ruff", "config"])
def test_validation_setup_failure(garden: Path, failure: str) -> None:
    # The tool launched by python -m finds this local module. Use an isolated
    # interpreter to hide site packages or run real Ruff with a broken config.
    tool = "ruff" if failure == "config" else failure
    if failure == "config":
        (garden / "bad.toml").write_text('line-length = "bad"\n')
        args = ["-I", "-m", "ruff", "--config", "bad.toml", "format", "rules"]
        diagnostic = "bad.toml"
    else:
        args = ["-I", "-S", "-m", tool]
        diagnostic = f"No module named {tool}"
    (garden / f"{tool}.py").write_text(
        "import subprocess, sys\n"
        'with open("calls", "a") as log: print("call", file=log)\n'
        f"raise SystemExit(subprocess.call([sys.executable, *{args!r}]))\n"
    )
    (garden / "spill").mkdir()
    for flags in ([], ["--spill", "spill"]):
        calls = garden / "calls"
        calls.write_text("")
        result = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", "judge", ".", "--map", "map.json", "--json", *flags],
            cwd=garden,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2, result.stderr
        assert not result.stdout and diagnostic in result.stderr
        assert "set aside" not in result.stderr
        assert calls.read_text().splitlines() == ["call"]


@pytest.mark.parametrize("problem", ["helper", "formatter", "lint"])
def test_validation_follows_the_bad_source(garden: Path, problem: str) -> None:
    path = garden / "rules/b.py"
    if problem == "helper":
        (garden / "helper.py").write_text("def incomplete(\n")
        path.write_text("import helper\n" + path.read_text())
        diagnostic = "helper.py"
    elif problem == "formatter":
        # Let Ruff report the parse error before mypy can catch it.
        (garden / "mypy.py").write_text("")
        path.write_text("def incomplete(\n")
        diagnostic = "rules/b.py:"
    else:
        path.write_text(path.read_text() + "\ndef undocumented(x: int) -> int:\n    return x\n")
        diagnostic = "D103"
    report = judge_both(garden)
    assert list(report["builds"]) == ["swing.a", "swing.c"]
    [stopped] = report["stopped"]
    assert stopped["file"] == "rules/b.py" and diagnostic in stopped["why"]
    assert report["findings"] and report["passed"] and report["gaps"]


@pytest.mark.parametrize("bad_type", [False, True])
def test_duplicate(garden: Path, bad_type: bool) -> None:
    path = garden / "rules/c.py"
    source = path.read_text().replace("swing.c", "swing.a")
    path.write_text(source + ('\nx: int = "bad"\n' if bad_type else ""))
    report = judge_both(garden)
    assert list(report["builds"]) == ["swing.b"]
    assert [s["file"] for s in report["stopped"]] == ["rules/a.py", "rules/c.py"]
    assert all("swing.a" in s["why"] for s in report["stopped"])
    assert [s["rule"] for s in report["stopped"]] == ["swing.a", "swing.a"]
    assert report["findings"] and report["passed"] and report["gaps"]
    if bad_type:
        assert "assignment" in report["stopped"][1]["why"]
        assert "1 built, 0 reused, 2 set aside" in run(garden, "compile", ".", "--out", "out", code=1)
        tried = json.loads(run(garden, "try", ".", "--json", code=1))
        assert [item["rule"]["id"] for item in tried["rules"]] == ["swing.b"]


def test_rejected_source_keeps_its_id_without_running(garden: Path) -> None:
    source = (garden / "rules/a.py").read_text()
    source = source.replace(", rule\n", ", rule as declare\n").replace('@rule(\n    "swing.a"', '@declare(id="swing.a"')
    (garden / "rules/c.py").write_text(source + '\nx: int = "bad"\nwith open("ran", "w"):\n    pass\n')
    report = judge_both(garden)
    assert not (garden / "ran").exists()
    assert list(report["builds"]) == ["swing.b"]
    assert [stop["rule"] for stop in report["stopped"]] == ["swing.a", "swing.a"]


def test_bad_settings(garden: Path) -> None:
    (garden / "rules/c.toml").write_text("[")
    report = judge_both(garden)
    assert list(report["builds"]) == ["swing.a", "swing.b"]
    assert report["stopped"][0]["rule"] == "swing.c"


@pytest.mark.parametrize("trial", [False, True])
def test_exit_during_import(garden: Path, trial: bool) -> None:
    if trial:
        for settings in (garden / "rules").glob("*.toml"):
            settings.write_text("trial = true\n" + settings.read_text())
        # Once loaded, a trial that fails its examples only stops under tried.
        settings = garden / "rules/c.toml"
        settings.write_text(settings.read_text().replace("1200", "1250"))
        loaded = judge_both(garden, code=0)
        assert not loaded["stopped"] and loaded["tried"]["findings"]
        assert [s["rule"] for s in loaded["tried"]["stopped"]] == ["swing.c"]
    (garden / "rules/c.py").write_text("raise SystemExit(0)\n")
    report = judge_both(garden)
    assert list(report["builds"]) == ["swing.a", "swing.b"]
    [stop] = report["stopped"]
    assert stop["file"] == "rules/c.py" and "SystemExit" in stop["why"]
    assert not report["tried"]["stopped"]
    healthy = report["tried"] if trial else report
    assert healthy["findings"] and healthy["passed"] and healthy["gaps"]


@pytest.mark.parametrize("suffix", ["cache", "said.json", "wasm"])
def test_output_error_is_a_setup_failure(garden: Path, suffix: str) -> None:
    blocked = Path(f"target/try/a.{suffix}")
    (garden / blocked).mkdir(parents=True)
    (garden / "spill").mkdir()
    for flags in ([], ["--spill", "spill"]):
        result = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", "judge", ".", "--map", "map.json", "--json", *flags],
            cwd=garden,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2
        assert not result.stdout and str(blocked) in result.stderr
        assert not list((garden / blocked.parent).glob("*.tmp"))


def test_invalid_examples(garden: Path) -> None:
    file = garden / "rules/c.py"
    file.write_text(file.read_text().partition("EXAMPLES =")[0] + "EXAMPLES = [1]\n")
    report = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))
    assert list(report["builds"]) == ["swing.a", "swing.b"]
    assert "examples" in report["stopped"][0]["why"]
    assert "FAILS" in run(garden, "check", ".", code=1)


def test_try_releases_map(garden: Path) -> None:
    """Each module in a folder used to leave its own copy of the whole map in the session."""
    from loxodrome.rules import core

    run(garden, "compile", ".", "--out", "out")
    args = [str(garden / name) for name in ("out/schema.json", "map.json", "out/a.wasm")]
    previous = core.selected()
    try:
        assert "map" in json.loads(core.try_files(args))
        assert not core.select(core.selected())
    finally:
        core.select(previous)


def test_check_rejects_python_only_rules(garden: Path) -> None:
    power = garden / "rules/a.py"
    power.write_text(power.read_text().replace("swing.seats == 0", "float(swing.seats) ** 2 == 0"))
    bad = garden / "rules/b.py"
    bad.write_text(bad.read_text() + '\nx: int = "bad"\n')
    for command in (["check", "."], ["judge", ".", "--map", "map.json"]):
        result = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", *command], cwd=garden, capture_output=True, text=True
        )
        assert result.returncode == 1, result
        if command[0] == "check":
            assert "ok    swing.c" in result.stdout
            assert "FAILS swing.a" in result.stdout and "FAILS swing.b" in result.stdout
            assert "ok    swing.a" not in result.stdout and "ok    swing.b" not in result.stdout
        assert "rules/a.py:" in result.stderr and "write `x * x`" in result.stderr
        assert "rules/b.py:" in result.stdout + result.stderr and "assignment" in result.stdout + result.stderr


def test_check_runs_compiled_examples_even_on_cache_hit(garden: Path) -> None:
    # Python integers have no upper bound. The same example stops the guest.
    path = garden / "rules/c.py"
    path.write_text(
        path.read_text().replace("swing.seats == 0", "swing.seats == 0 or swing.seats * 4611686018427387904 < 0")
    )
    settings = garden / "rules/c.toml"
    settings.write_text("trial = true\n" + settings.read_text())
    assert "3 built" in run(garden, "compile", ".")
    checked = run(garden, "check", ".", "swing.c", "rules/c.py", code=1)
    assert checked.count("FAILS swing.c: 7 examples") == 2 and "stopped" in checked and "swing.a" not in checked


def test_check_uses_judge_build_and_settings_without_a_map(garden: Path) -> None:
    (garden / "data").mkdir()
    (garden / "data/bad.json").write_text("{")
    assert run(garden, "check", ".").count("ok   ") == 3
    assert "0 built, 3 reused" in run(garden, "compile", ".")
    (garden / "target/try/b.toml").write_text("[")
    (garden / "rules/c.toml").write_text("[")
    checked = run(garden, "check", ".", code=1)
    assert "ok    swing.a" in checked and "FAILS swing.b" in checked and "FAILS swing.c" in checked
    assert "rules/c.toml" in checked


def test_check_reports_each_compiler_refusal(garden: Path) -> None:
    expressions = ["[swing.seats].pop()", "sum([float(swing.seats)])", "_copy(swing.seats)"]
    for name, expression in zip("abc", expressions):
        source = garden / f"rules/{name}.py"
        source.write_text(source.read_text().replace("swing.seats == 0", f"{expression} == 0"))
    path = garden / "rules/c.py"
    path.write_text(
        path.read_text()
        + "\n\ndef _copy(n: int) -> int:\n    if n <= 0:\n        return n\n    return 1 + _copy(n - 1)\n"
    )
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "check", "."], cwd=garden, capture_output=True, text=True
    )
    assert result.returncode == 1 and result.stdout.count("FAILS") == 3 and "ok " not in result.stdout
    for name, reason in zip("abc", ["pop", "add floats in a loop", "calls itself"]):
        assert any(f"rules/{name}.py:" in line and reason in line for line in result.stderr.splitlines()), result


def test_integer_square(garden: Path) -> None:
    path = garden / "rules/a.py"
    helper = """

def _number(seen: list[int]) -> int:
    seen.append(1)
    return -3
"""
    code = """    seen: list[int] = []
    if -_number(seen)**2 != -9 or len(seen) != 1 or (-3)**2 != 9:
        return Measured.nothing()
"""
    path.write_text(path.read_text().replace("    if swing.seats", code + "    if swing.seats") + helper)
    assert "ok    swing.a" in run(garden, "check", ".", "swing.a")
    # Keep the Python examples passing so the compiled square reaches the overflow check.
    path.write_text(path.read_text().replace("return -3", "return 3037000500").replace("!= -9", ">= 0"))
    assert "stopped" in run(garden, "check", ".", "swing.a", code=1)


def test_list_count(garden: Path) -> None:
    path = garden / "rules/a.py"
    helper = """

def _needle(items: list[int]) -> int:
    items.append(2)
    return 2
"""
    code = """    items: list[int] = []
    if items.count(2) != 0:
        return Measured.nothing()
    items.append(2)
    if items.count(_needle(items)) != 2 or len(items) != 2:
        return Measured.nothing()
    if [1, 2, 1].count(1) != 2 or [0.0, -0.0].count(0.0) != 2 or ["a", "b"].count("b") != 1:
        return Measured.nothing()
"""
    path.write_text(path.read_text().replace("    if swing.seats", code + "    if swing.seats") + helper)
    assert "ok    swing.a" in run(garden, "check", ".", "swing.a")


def test_extend_list(garden: Path) -> None:
    path = garden / "rules/a.py"
    code = """    items: list[int] = []
    other = items
    items += [1, 2]
    items += other
    other += other
    items += []
    if len(items) != 8 or len(other) != 8 or items[4] != 1 or other[7] != 2:
        return Measured.nothing()
"""
    path.write_text(path.read_text().replace("    if swing.seats", code + "    if swing.seats"))
    assert "ok    swing.a" in run(garden, "check", ".", "swing.a")


def test_check_types_after_ruff(garden: Path) -> None:
    path = garden / "rules/a.py"
    path.write_text("from typing import Literal\n" + path.read_text() + "\nCOUNT = 1  # type: Literal[1]\n")
    checked = run(garden, "check", ".", code=1)
    assert "import Literal" not in path.read_text()
    assert "FAILS swing.a" in checked and "Literal" in checked and "ok    swing.b" in checked
    [stop] = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert stop["rule"] == "swing.a" and "Literal" in stop["why"]


def test_check_absolute_selector(garden: Path) -> None:
    checked = run(garden, "check", str(garden), str(garden / "rules/b.py"))
    assert "ok    swing.b" in checked and checked.count("ok   ") == 1


def test_check_repeats_selectors_in_order(garden: Path) -> None:
    checked = run(garden, "check", ".", "swing.b", "rules/a.py", "rules/b.py", "swing.b")
    assert [line.split()[1] for line in checked.splitlines()[1:]] == ["swing.b:", "swing.a:", "swing.b:", "swing.b:"]


def test_check_filter_does_not_edit_neighbours(garden: Path) -> None:
    neighbour = garden / "rules/c.py"
    before = "import os\n" + neighbour.read_text()
    neighbour.write_text(before)
    assert "ok    swing.b" in run(garden, "check", ".", "swing.b")
    assert neighbour.read_text() == before


def test_filtered_duplicate_is_a_setup_error(garden: Path) -> None:
    path = garden / "rules/c.py"
    path.write_text(path.read_text().replace("swing.c", "swing.a"))
    for name in ("swing.a", "rules/a.py", "swing.b"):
        assert run(garden, "check", ".", name, code=2) == ""
    output = run(garden, "check", ".", code=1).splitlines()
    assert output[1].startswith("FAILS rules/a.py: two rules are called swing.a")
    assert output[2].startswith("FAILS rules/c.py: two rules are called swing.a")
    assert output[3] == "ok    swing.b: 7 examples"


def test_check_computed_selector(garden: Path) -> None:
    path = garden / "rules/a.py"
    source = path.read_text().replace('"swing.a"', "NAME").replace("@rule(", 'NAME = "swing.a"\n\n\n@rule(')
    path.write_text(source)
    assert "ok    swing.a" in run(garden, "check", ".", "swing.a")


def test_filtered_check_after_said_reads_current_examples(garden: Path) -> None:
    file = garden / "rules/a.py"
    run(garden, "said", ".", "swing.a")
    # Another interpreter can leave timestamp-based bytecode beside the rule.
    py_compile.compile(str(file), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    before = file.stat()
    file.write_text(file.read_text().replace("mm(2_400), 2", "mm(2_400), 5"))
    os.utime(file, ns=(before.st_atime_ns, before.st_mtime_ns))
    output = run(garden, "check", ".", "swing.a", code=1)
    assert "FAILS swing.a:" in output and "480 mm" in output


@pytest.mark.parametrize("suffix", [".ts", ".rs"])
def test_check_without_python_rules(garden: Path, suffix: str) -> None:
    for file in (garden / "rules").glob("*.py"):
        file.unlink()
    (garden / "rules/a").with_suffix(suffix).write_bytes(b"\xff")
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "check", "."], cwd=garden, capture_output=True, text=True
    )
    assert result.returncode == 0 and "ok " not in result.stdout
    assert result.stderr == "lox check: skipped 1 Rust or TypeScript file. Only Python rules were checked.\n"


@pytest.mark.parametrize("suffix", [".ts", ".rs"])
def test_check_names_both_sources_of_a_duplicate(garden: Path, suffix: str) -> None:
    other = garden / "rules/earlier"
    source = Path("example/playground/rules/swing_room").with_suffix(suffix).read_text()
    other.with_suffix(suffix).write_text(source.replace("swing.room", "swing.c"))
    other.with_suffix(".toml").write_bytes((garden / "rules/c.toml").read_bytes())
    for selectors in ((), ("swing.c",)):
        out = run(garden, "check", ".", *selectors, code=1)
        assert "FAILS swing.c:" in out and "rules/c.py" in out and f"rules/earlier{suffix}" in out
        assert "ok    swing.c" not in out
    # The judge takes one source per stem, preferring Python.
    other.with_suffix(suffix).rename(garden / f"rules/c{suffix}")
    assert "ok    swing.c" in run(garden, "check", ".", "swing.c")


def unreadable_id(garden: Path, other: Path, *selectors: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "check", ".", *selectors],
        cwd=garden,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2 and "ok    " not in result.stdout, (result.stdout, result.stderr)
    assert str(other.relative_to(garden)) in result.stderr and "cannot read the rule id" in result.stderr


def test_check_refuses_even_a_computable_id_in_a_checkout(garden: Path) -> None:
    (garden / "typescript").symlink_to(Path("typescript").resolve(), target_is_directory=True)
    source = Path("example/playground")
    (garden / "words.ts").write_bytes((source / "words.ts").read_bytes())
    other = garden / "rules/earlier.ts"
    other.write_text((source / "rules/swing_room.ts").read_text().replace('"swing.room"', '"swing." + "a"'))
    other.with_suffix(".toml").write_bytes((garden / "rules/a.toml").read_bytes())
    unreadable_id(garden, other, "swing.a")
    assert not (garden / "kinds.ts").exists()


@pytest.mark.parametrize(
    ("suffix", "source"),
    [
        ("ts", 'export default rule({ /* id: "other", */ horizon, id: "swing.a" });'),
        (
            "rs",
            '/* outer /* inner */ pub const RULE: Rule<i64> = Rule::new("other", 1); */\n'
            'pub const RULE: Rule<i64> = Rule::new("swing.a", 1);',
        ),
        ("ts", 'const s = `export default rule({id: "other"});`;\nexport default rule({id: "swing.a"});'),
        ("rs", 'const S: &str = r#"Rule::new("other", 1)"#;\npub const RULE: Rule<i64> = Rule::new("swing.a", 1);'),
    ],
)
def test_check_reads_only_the_live_declaration(garden: Path, suffix: str, source: str) -> None:
    other = garden / f"rules/other.{suffix}"
    other.write_text(source)
    out = run(garden, "check", ".", "swing.a", code=1)
    assert "two rules are called swing.a" in out and "rules/a.py" in out and f"rules/other.{suffix}" in out


@pytest.mark.parametrize(
    ("suffix", "source"),
    [
        ("ts", 'export default rule({id: "other", id: "swing.a"});'),
        ("ts", 'export default rule({id: "other", ...more});'),
        ("ts", 'export default rule({id: "other", id});'),
        ("ts", 'export default rule({id: "other", version: 1}); const extra = rule({id: "swing.a"});'),
        (
            "rs",
            'pub const RULE: Rule<i64> = Rule::new("other", 1);\n'
            'pub const SECOND: Rule<i64> = Rule::new("swing.a", 1);',
        ),
        ("rs", 'pub const RULE: Rule<i64> = Rule::new(concat!("swing.", "a"), 1);'),
        ("ts", 'const s = `export default rule({id: "swing.a"});`;'),
        ("rs", 'const S: &str = r#"pub const RULE: Rule<i64> = Rule::new("swing.a", 1);"#;'),
        ("ts", '// export default rule({id: "other"});'),
        ("rs", '/* pub const RULE: Rule<i64> = Rule::new("other", 1); */'),
    ],
)
def test_check_needs_one_literal_id(garden: Path, suffix: str, source: str) -> None:
    other = garden / f"rules/other.{suffix}"
    other.write_text(source)
    unreadable_id(garden, other)


@pytest.mark.parametrize("suffix", ["ts", "rs"])
def test_check_cannot_exclude_a_duplicate_from_an_imported_id(garden: Path, suffix: str) -> None:
    source = Path("example/playground")
    helpers = garden / "helpers"
    helpers.mkdir()
    if suffix == "ts":
        (garden / "typescript").symlink_to(Path("typescript").resolve(), target_is_directory=True)
        (garden / "words.ts").write_bytes((source / "words.ts").read_bytes())
        (helpers / "ids.ts").write_text('export const ID = "swing.a";\n')
        declaration, imported = "export default rule", 'import { ID } from "../helpers/ids.ts";'
    else:
        (helpers / "ids.rs").write_text('pub const ID: &str = "swing.a";\n')
        declaration, imported = "pub const RULE", '#[path = "../helpers/ids.rs"] mod ids;\nuse ids::ID;'
    other = garden / f"rules/other.{suffix}"
    text = (source / f"rules/swing_room.{suffix}").read_text().replace('"swing.room"', "ID")
    other.write_text(text.replace(declaration, f"{imported}\n{declaration}"))
    other.with_suffix(".toml").write_bytes((garden / "rules/a.toml").read_bytes())
    for selectors in ((), ("swing.a",)):
        unreadable_id(garden, other, *selectors)


def test_check_counts_shadowed_sources_without_reading_them(garden: Path) -> None:
    for name in ("a.ts", "b.ts", "b.rs"):
        (garden / "rules" / name).write_bytes(b"\xff")
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "check", "."], cwd=garden, capture_output=True, text=True
    )
    assert result.returncode == 0 and result.stdout.count("ok   ") == 3
    assert result.stderr == "lox check: skipped 3 Rust or TypeScript files. Only Python rules were checked.\n"


def test_check_against_release(garden: Path) -> None:
    """Set LOX_010 to the absolute path of lox in a venv with the released loxodrome==0.1.0."""
    release = os.environ.get("LOX_010")
    if not release:
        pytest.skip("set LOX_010 to compare with the released command")
    differences = []

    def compare(label: str, *args: str) -> None:
        def call(*cli: str) -> tuple[int, bytes, bytes]:
            result = subprocess.run([*cli, "check", *args], cwd=garden, capture_output=True)
            return result.returncode, result.stdout, result.stderr

        old = call(release)
        new = call(sys.executable, "-m", "loxodrome.rules.command")
        if new != old:
            differences.append((label, args, old, new))

    file = garden / "rules/c.py"
    for args in (
        (".",),
        (str(garden), str(file)),
        (".", "swing.b", "rules/a.py", "swing.b"),
        (".", "missing"),
        (".", "rules/gone.py"),
        ("missing",),
    ):
        compare("selectors", *args)
    source = file.read_text()
    settings = file.with_suffix(".toml")
    original = settings.read_text()
    for label, text in (
        ("syntax", "def broken(\n"),
        ("import", "import missing_helper\n" + source),
        ("exception", "raise RuntimeError('broken')\n"),
        ("no rule", ""),
        ("duplicate", source.replace("swing.c", "swing.a")),
        ("examples", source.partition("EXAMPLES =")[0] + "EXAMPLES = 1\n"),
        ("wrong", source.replace("mm(1_199)", "mm(1_198)")),
        ("settings", source),
    ):
        file.write_text(text)
        settings.write_text("[" if label == "settings" else original)
        for selectors in ((), ("swing.b",), ("swing.c",), ("rules/c.py",)):
            compare(label, ".", *selectors)
    assert not differences, differences[0]


def test_check_reloads_the_edited_declaration(garden: Path) -> None:
    path = garden / "rules/a.py"
    label = 'def _label() -> str:\n    return str(globals()["os"].name)\n\n\n'
    source = path.read_text().replace('"Two seats on 2.4 m, which is just enough"', "_label()")
    path.write_text("import os\n" + source.replace("EXAMPLES =", label + "EXAMPLES ="))
    checked = run(garden, "check", ".", "swing.a", code=1)
    assert "FAILS swing.a: 7 examples" in checked and "KeyError" in checked
    assert "import os" not in path.read_text()
    run(garden, "compile", "rules/a.py", code=2)


def test_check_json_keeps_compiler_locations_and_mixed_ids(garden: Path) -> None:
    file = garden / "rules/a.py"
    file.write_text(file.read_text().replace("swing.seats == 0", "float(swing.seats) ** 2 == 0"))
    other = garden / "rules/other.ts"
    other.write_text('export default rule({ /* id: "other", */ id: "swing.b" });')
    report = json.loads(run(garden, "--json", "check", ".", code=1))
    assert report["cli"]["exit"] == 1 and not report["cli"]["ok"]
    assert [(r["id"], r["ok"]) for r in report["rules"]] == [("swing.a", False), ("swing.b", False), ("swing.c", True)]
    compiler, duplicate = report["cli"]["problems"]
    assert compiler["file"] == "rules/a.py" and compiler["rule"] == "swing.a"
    assert "write `x * x`" in compiler["message"] and "**" in file.read_text().splitlines()[compiler["line"] - 1]
    assert (
        duplicate["rule"] == "swing.b"
        and "rules/b.py" in duplicate["message"]
        and "rules/other.ts" in duplicate["message"]
    )
    page = json.loads(run(garden, "check", ".", "--json", "--limit", "1", "--offset", "2", code=1))
    assert page["rules"] == report["rules"][2:] and page["cli"]["page"]["totals"]["cli.problems"] == 2
    other.write_text('export default rule({ id: "swing." + "b" });')
    refused = json.loads(run(garden, "--json", "check", ".", "swing.c", code=2))
    assert refused["cli"]["exit"] == 2 and not refused["rules"]
    [issue] = refused["cli"]["problems"]
    assert issue["file"] == "rules/other.ts" and "cannot read the rule id" in issue["message"]
