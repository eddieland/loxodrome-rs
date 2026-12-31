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


def invoke(path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=path, capture_output=True, text=True
    )


def run(path: Path, *args: str, code: int = 0) -> str:
    result = invoke(path, *args)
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


@pytest.mark.parametrize("failure", ["mypy", "ruff", "config", "silent mypy", "silent format", "silent lint"])
def test_validation_setup_failure(
    garden: Path, failure: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from loxodrome.rules import command

    monkeypatch.chdir(garden)
    tool = "mypy" if "mypy" in failure else "ruff"
    bad = garden / "bad.toml"
    bad.write_text('line-length = "bad"\n')
    run_tool = subprocess.run
    calls = []

    def fail(args: list[str | Path], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if (tool == "mypy") != ("mypy" in args) or failure == "silent lint" and "check" not in args:
            return run_tool(args, **kwargs)
        calls.append(tool)
        if failure.startswith("silent"):
            return subprocess.CompletedProcess(args, 0, "", "")
        if failure == "config":
            args[args.index("--config") + 1] = bad
            return run_tool(args, **kwargs)
        return run_tool([sys.executable, "-I", "-S", "-m", tool], **kwargs)

    monkeypatch.setattr(subprocess, "run", fail)
    (garden / "spill").mkdir()
    judge = ["judge", ".", "--map", "map.json", "--json"]
    for args in (["check", "."], judge, [*judge, "--spill", "spill"]):
        calls.clear()
        assert command.run(args, "legacy", "") == 2
        assert calls == [tool]
        out, err = capsys.readouterr()
        assert not out and "set aside" not in err
        assert ("bad.toml" if failure == "config" else tool) in err
        assert not Path("target/try/.checked").exists()


@pytest.mark.parametrize("problem", ["helper", "formatter", "lint"])
def test_validation_follows_the_bad_source(garden: Path, problem: str) -> None:
    path = garden / "rules/b.py"
    if problem == "helper":
        (garden / "helper.py").write_text("def incomplete(\n")
        path.write_text("import helper\n" + path.read_text())
        diagnostic = "helper.py"
    elif problem == "formatter":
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
        result = invoke(garden, "judge", ".", "--map", "map.json", "--json", *flags)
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
        result = invoke(garden, *command)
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
    result = invoke(garden, "check", ".")
    assert result.returncode == 1 and result.stdout.count("FAILS") == 3 and "ok " not in result.stdout
    for name, reason in zip("abc", ["pop", "add floats in a loop", "calls itself"]):
        assert any(f"rules/{name}.py:" in line and reason in line for line in result.stderr.splitlines()), result


def test_check_types_after_ruff(garden: Path) -> None:
    path = garden / "rules/a.py"
    path.write_text("from typing import Literal\n" + path.read_text() + "\nCOUNT = 1  # type: Literal[1]\n")
    checked = run(garden, "check", ".", code=1)
    assert "import Literal" not in path.read_text()
    assert "FAILS swing.a" in checked and "Literal" in checked and "ok    swing.b" in checked
    [stop] = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert stop["rule"] == "swing.a" and "Literal" in stop["why"]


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
    result = invoke(garden, "check", ".")
    assert result.returncode == 0 and "ok " not in result.stdout
    assert result.stderr == "lox check: skipped 1 Rust or TypeScript file. Only Python rules were checked.\n"


def test_check_mixed_folder_reports_only_python_rules(garden: Path) -> None:
    expected = run(garden, "check", ".")
    (garden / "rules/other.ts").write_text('export default rule({ id: "swing.a" });')
    (garden / "rules/broken.rs").write_bytes(b"\xff")
    warning = (
        "The wheel gives an ok only for Python rules. Skipped 2 Rust or TypeScript files. Use make judge in a checkout."
    )
    result = invoke(garden, "check", ".")
    assert result.returncode == 0 and result.stdout == expected
    assert result.stderr == warning + "\n"
    report = json.loads(run(garden, "--json", "check", "."))
    assert report["warning"] == warning and not report["cli"]["problems"]
    assert [r["id"] for r in report["rules"] if r["ok"]] == ["swing.a", "swing.b", "swing.c"]
    run(garden, "check", ".", "missing", code=2)


def test_check_against_release(garden: Path) -> None:
    """Compare with the released command, including whitespace, stderr and exit codes."""
    release = os.environ.get("LOX_011") or os.environ.get("LOX_010", "")
    if not release:
        pytest.skip("set LOX_011 to the absolute path of the released command")

    def compare(label: str, *args: str) -> None:
        def call(*cli: str) -> tuple[int, bytes, bytes]:
            result = subprocess.run([*cli, "check", *args], cwd=garden, capture_output=True)
            return result.returncode, result.stdout, result.stderr

        assert call(release) == call(sys.executable, "-m", "loxodrome.rules.command"), (label, args)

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


def test_check_reloads_the_edited_declaration(garden: Path) -> None:
    path = garden / "rules/a.py"
    label = 'def _label() -> str:\n    return str(globals()["os"].name)\n\n\n'
    source = path.read_text().replace('"Two seats on 2.4 m, which is just enough"', "_label()")
    path.write_text("import os\n" + source.replace("EXAMPLES =", label + "EXAMPLES ="))
    checked = run(garden, "check", ".", "swing.a", code=1)
    assert "FAILS swing.a: 7 examples" in checked and "KeyError" in checked
    assert "import os" not in path.read_text()
    run(garden, "compile", "rules/a.py", code=2)


@pytest.mark.parametrize("via", ["rules.a", "seat_values", "seats"])
def test_check_reloads_imports_after_ruff(garden: Path, via: str) -> None:
    a, b = garden / "rules/a.py", garden / "rules/b.py"
    # Make the first import visible in another rule's examples.
    a.write_text(
        "import os\nfrom pathlib import Path\n\n"
        + a.read_text()
        + '\nSEATS = 2 if Path(__file__).read_text().startswith("import os") else 5\n'
    )
    if via != "rules.a":
        (garden / "seat_values.py").write_text("from rules.a import SEATS as SEATS\n")
    if via == "seats":
        (garden / "seats").mkdir()
        (garden / "seats/__init__.py").write_text("from seat_values import SEATS as SEATS\n")
    source = b.read_text().replace("from words", f"from {via} import SEATS\nfrom words")
    b.write_text(source.replace("mm(2_400), 2", "mm(2_400), SEATS"))
    before = b.read_bytes()
    checked = run(garden, "check", ".", code=1)
    assert not a.read_text().startswith("import os") and b.read_bytes() == before
    assert "FAILS swing.b: 7 examples" in checked and "480 mm" in checked
    assert "ok    swing.a" in checked and "ok    swing.c" in checked
    [stop] = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert stop["rule"] == "swing.b" and "480 mm" in stop["why"]


def test_check_json_keeps_compiler_locations(garden: Path) -> None:
    file = garden / "rules/a.py"
    file.write_text(file.read_text().replace("swing.seats == 0", "float(swing.seats) ** 2 == 0"))
    (garden / "rules/other.ts").write_bytes(b"\xff")
    report = json.loads(run(garden, "--json", "check", ".", code=1))
    assert report["warning"] == (
        "The wheel gives an ok only for Python rules. Skipped 1 Rust or TypeScript file. Use make judge in a checkout."
    )
    assert report["cli"]["exit"] == 1 and not report["cli"]["ok"]
    assert [(r["id"], r["ok"]) for r in report["rules"]] == [("swing.a", False), ("swing.b", True), ("swing.c", True)]
    [compiler] = report["cli"]["problems"]
    assert compiler["file"] == "rules/a.py" and compiler["rule"] == "swing.a"
    assert "write `x * x`" in compiler["message"] and "**" in file.read_text().splitlines()[compiler["line"] - 1]
    page = json.loads(run(garden, "check", ".", "--json", "--limit", "1", "--offset", "2", code=1))
    assert page["rules"] == report["rules"][2:] and page["cli"]["page"]["totals"]["cli.problems"] == 1
    assert page["warning"] == report["warning"]


PRIVATE = [
    ("explain", "swing.a/by-the-gate", ".", "--map", "map.json"),
    ("find", ".", "Swing.seats"),
    ("fuzz", "rules/a.py", "--cases", "1"),
]


def test_package_precedes_a_file_in_every_command(garden: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import core
    from loxodrome.rules.load import Use

    monkeypatch.chdir(garden)
    package = Path("words/__init__.py")
    package.parent.mkdir()
    module = Path("words.py")
    package.write_bytes(module.read_bytes())
    module.write_text(module.read_text().replace("/ swing.seats", "/ 1"))
    use = Use(Path("."))
    rule = use.rule("swing.a")
    assert "words.__init__" in dict(rule.inputs) and "words" not in dict(rule.inputs)
    Path("said.json").write_text(rule.said(use.schema))
    assert core.command("compile", ["rules/a.py", "said.json", "out.wasm"]) == 0
    assert run(garden, "check", ".").count("ok   ") == 3
    assert "3 reused" in run(garden, "compile", ".")
    for args in PRIVATE:
        run(garden, *args)
    assert not judge_both(garden, code=4)["stopped"]
    package.write_bytes(module.read_bytes())
    assert run(garden, "check", ".", code=1).count("FAILS") == 3
    assert len(judge_both(garden)["stopped"]) == 3


def test_check_loads_words_once_without_editing(garden: Path) -> None:
    calls = garden / "calls"
    calls.write_text("")
    helper = garden / "words.py"
    source = helper.read_text().replace(
        "from loxodrome.rules", "import os\nfrom pathlib import Path\n\nfrom loxodrome.rules"
    )
    helper.write_text(source + '\nCALLS = Path("calls")\nWROTE = CALLS.write_text(CALLS.read_text() + "x")\n')
    assert run(garden, "check", ".").count("ok   ") == 3
    assert calls.read_text() == "x" and "import os" in helper.read_text()
    assert "3 reused" in run(garden, "compile", ".")
    assert calls.read_text() == "xx"


def test_use_reads_helpers_once_per_load(garden: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import ModuleType

    from loxodrome.rules.check import check
    from loxodrome.rules.load import Use

    monkeypatch.chdir(garden)
    unrelated = ModuleType("words")
    monkeypatch.setitem(sys.modules, "words", unrelated)
    helper = Path("words.py")
    helper.write_text(helper.read_text() + '\nwith open("calls", "a") as log: log.write("x")\n')
    first = Use(Path("."))
    before = helper.stat()
    helper.write_text(helper.read_text().replace("/ swing.seats", "/ (1 + 1 + 1)"))
    assert before.st_size == helper.stat().st_size
    os.utime(helper, ns=(before.st_atime_ns, before.st_mtime_ns))
    second = Use(Path("."))
    assert sys.modules["words"] is unrelated
    assert Path("calls").read_text() == "xx"
    assert check(first.schema, first.rule("swing.a")) == []
    assert check(second.schema, second.rule("swing.a"))


def test_two_import_roots_in_one_interpreter(garden: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from shutil import copytree

    from loxodrome.rules.check import check
    from loxodrome.rules.load import Use

    other = copytree(garden, garden / "other", ignore=lambda _folder, _names: {"other"})
    helper = other / "words.py"
    helper.write_text(helper.read_text().replace("/ swing.seats", "/ 1"))
    monkeypatch.chdir(garden)
    first = Use(Path("."))
    monkeypatch.chdir(other)
    second = Use(Path("."))
    assert check(second.schema, second.rule("swing.a"))
    assert check(first.schema, first.rule("swing.a")) == []


@pytest.mark.parametrize("package", [False, True])
def test_imported_words_under_a_namespace(garden: Path, package: bool) -> None:
    words = garden / "words.py"
    lib = garden / "shared"
    lib.mkdir()
    target = lib / "words.py"
    if package:
        (lib / "words").mkdir()
        (lib / "words/__init__.py").write_text("from shared.parts import draw_swing as draw_swing, room as room\n")
        target = lib / "parts.py"
    words.rename(target)
    for rule in (garden / "rules").glob("*.py"):
        rule.write_text(rule.read_text().replace("from words", "from shared.words"))
    assert run(garden, "check", ".").count("ok   ") == 3
    assert "3 reused" in run(garden, "compile", ".")
    for args in PRIVATE:
        run(garden, *args)
    target.write_text(target.read_text().replace("/ swing.seats", "/ 1"))
    assert run(garden, "check", ".", code=1).count("FAILS") == 3
    assert "3 built" in run(garden, "compile", ".")


def test_check_follows_helpers_outside_the_folder(garden: Path) -> None:
    yard = garden / "yard"
    yard.mkdir()
    for name in ("schema.toml", "rules", "words.py"):
        (garden / name).rename(yard / name)
    for file in [yard / "words.py", *(yard / "rules").glob("*.py")]:
        file.write_text(
            file.read_text().replace("from kinds", "from yard.kinds").replace("from words", "from yard.words")
        )
    helper = garden / "seat_values.py"
    helper.write_text(
        'import os\nfrom pathlib import Path\n\nSEATS = 2 if Path(__file__).read_text().startswith("import os") else 5\n'
    )
    (garden / "shared").mkdir()
    (garden / "shared/seats.py").write_text("from seat_values import SEATS as SEATS\n")
    (yard / "values.py").write_text("from shared.seats import SEATS as SEATS\n")
    rule = yard / "rules/b.py"
    rule.write_text("from yard.values import SEATS\n" + rule.read_text().replace("mm(2_400), 2", "mm(2_400), SEATS"))
    before = helper.read_bytes()
    assert "ok    swing.b" in run(garden, "check", "yard", "swing.b")
    assert helper.read_bytes() == before
    helper.write_text(helper.read_text().removeprefix("import os\n"))
    checked = run(garden, "check", "yard", "swing.b", code=1)
    assert "FAILS swing.b: 7 examples" in checked and "480 mm" in checked
    [stop] = json.loads(run(garden, "judge", "yard", "--map", "map.json", "--json", code=1))["stopped"]
    assert stop["rule"] == "swing.b" and "480 mm" in stop["why"]


def test_one_spelling_for_validation(garden: Path) -> None:
    rule = garden / "rules/a.py"
    checked = run(garden, "check", str(garden), str(rule))
    assert "ok    swing.a" in checked and checked.count("ok   ") == 1
    rule.write_text(rule.read_text() + '\nBAD: int = "text"\n')
    for selector in ("./rules/a.py", "rules/a.py", str(rule)):
        assert "assignment" in run(garden, "check", ".", selector, code=1)


def test_warm_check(garden: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import build, core

    run(garden, "check", ".")
    monkeypatch.chdir(garden)
    monkeypatch.delattr(subprocess, "run")
    monkeypatch.delattr(core, "compile_sources")
    use, batch = build.checking(Path("."), [], {})
    assert not build.check(batch, use.rules) and batch.reused == 3


def test_source_names_and_links(garden: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import build

    rule = garden / "rules/a.py"
    dotted = rule.rename(rule.with_name("a.b.py"))
    (garden / "rules/a").mkdir()
    (garden / "rules/a/b.py").write_bytes(dotted.read_bytes())
    assert "Python name" in run(garden, "check", ".", code=1)
    original = dotted.rename(garden / "one.txt")
    untouched = original.read_bytes()
    rule.symlink_to("../one.txt")
    helper = garden / "one.py"
    helper.write_text("A=1\n")
    assert "ok    swing.a" in run(garden, "check", ".")
    assert rule.is_symlink() and original.read_bytes() == untouched
    assert helper.read_text() == "A=1\n"
    original.rename(helper)
    before = "import os\nfrom words import draw_swing, room\n" + helper.read_text().replace(
        "from words import draw_swing, room\n", ""
    )
    helper.write_text(before)
    rule.unlink()
    rule.symlink_to("../one.py")
    assert "ok    swing.a" in run(garden, "check", ".")
    monkeypatch.chdir(garden)
    use, _ = build.checking(Path("."), [], {})
    assert "import os" not in dict(use.rule("swing.a").inputs)["rules.a"]
    assert rule.is_symlink() and helper.read_text() == before


@pytest.mark.parametrize("call", ["__import__", "importlib.import_module"])
def test_dynamic_example_imports(garden: Path, call: str) -> None:
    rule = garden / "rules/a.py"
    prefix = "import importlib\n" if call.startswith("importlib.") else ""
    helper = garden / "seating.py"
    helper.write_text("COUNT = 2\n")
    read = f'def _seats() -> int:\n    return int({call}("seating").COUNT)\n\n'
    text = rule.read_text().replace("mm(2_400), 2", "mm(2_400), _seats()")
    rule.write_text(prefix + text.replace("EXAMPLES =", read + "EXAMPLES ="))
    assert "ok    swing.a" in run(garden, "check", ".")
    assert not judge_both(garden, code=4)["stopped"]
    helper.write_text("COUNT = 5\n")
    assert "FAILS swing.a" in run(garden, "check", ".", code=1)
    [stop] = judge_both(garden)["stopped"]
    assert stop["rule"] == "swing.a" and "480 mm" in stop["why"]


def test_only_imported_files(garden: Path) -> None:
    (garden / "math").mkdir()
    (garden / "shared").mkdir()
    (garden / "words.py").rename(garden / "shared/__init__.py")
    (garden / "shared/room.py").write_text("broken(\n")
    for file in (garden / "rules").glob("*.py"):
        file.write_text(
            "from math import floor\n" + file.read_text().replace("from words", "from shared") + "\nN = floor(1.5)\n"
        )
    assert run(garden, "check", ".").count("ok   ") == 3


def test_same_second_edit_two_imports_down(
    garden: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from loxodrome.rules import command

    monkeypatch.chdir(garden)
    # Keep this seats.py off the import path of later tests.
    monkeypatch.syspath_prepend(garden)
    rule = garden / "rules/a.py"
    rule.write_text("from seats import N\n" + rule.read_text() + "\nTOTAL = N\n")
    (garden / "seats.py").write_text("from values import N as N\n")
    values = garden / "values.py"
    values.write_text("N: int = 124\n")
    # Give both temporary copies the same whole-second timestamp, even on slow CI.
    run_tool = subprocess.run

    def same_second(args: list[str | Path], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "mypy" in args:
            os.utime(Path(kwargs["cwd"]) / "values.py", (1700000000, 1700000000))
        return run_tool(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", same_second)
    assert command.run(["check", "."], "legacy", "") == 0
    values.write_text('N: int = "x"\n')
    assert command.run(["check", "."], "legacy", "") == 1
    assert "values.py:1: error:" in capsys.readouterr().out
    [stop] = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert stop["rule"] == "swing.a" and "assignment" in stop["why"]


def test_dotted_folder_cannot_select_another_tree(garden: Path) -> None:
    from shutil import copytree

    dotted = garden / "a.b"
    dotted.mkdir()
    for name in ("schema.toml", "words.py", "rules"):
        (garden / name).rename(dotted / name)
    for file in [dotted / "words.py", *(dotted / "rules").glob("*.py")]:
        file.write_text(
            file.read_text().replace("from kinds", "from a.b.kinds").replace("from words", "from a.b.words")
        )
    other = copytree(dotted, garden / "a/b")
    decoy = other / "rules/a.py"
    original = "import os\n" + decoy.read_text()
    decoy.write_text(original)
    for args in (("check", "a.b"), ("judge", "a.b", "--map", "map.json")):
        result = invoke(garden, *args)
        assert result.returncode and "a.b" in result.stderr
        assert decoy.read_text() == original


@pytest.mark.parametrize("config", [True, False])
def test_mypy_ignores_user_settings(garden: Path, monkeypatch: pytest.MonkeyPatch, config: bool) -> None:
    rule = garden / "rules/a.py"
    if config:
        monkeypatch.setenv("HOME", str(garden))
        (garden / ".mypy.ini").write_text("[mypy]\nignore_errors = True\n")
        rule.write_text(rule.read_text() + '\nN: int = "x"\n')
    else:
        stubs = garden / "stubs"
        stubs.mkdir()
        (stubs / "math.pyi").write_text("def floor(n: float) -> str: ...\n")
        monkeypatch.setenv("MYPYPATH", str(stubs))
        rule.write_text("from math import floor\n" + rule.read_text() + "\nN: str = floor(1.2)\n")
    assert "assignment" in run(garden, "check", ".", code=1)


def test_dangling_rule_is_not_skipped(garden: Path) -> None:
    (garden / "rules/gone.py").symlink_to("../missing.py")
    checked = run(garden, "check", ".", code=1)
    assert "gone.py" in checked and checked.count("ok   ") == 3
    [stop] = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert stop["file"] == "rules/gone.py"


@pytest.mark.parametrize("package, direct", [(False, False), (True, False), (True, True)])
def test_example_helper(garden: Path, package: bool, direct: bool) -> None:
    shared = garden / "shared"
    shared.mkdir()
    if package:
        (shared / "__init__.py").touch()
    values = shared / "values.py"
    values.write_text('try:\n    SEATS = int("2")\nexcept ValueError:\n    SEATS = 0\n')
    rule = garden / "rules/a.py"
    use, name = (
        ("from shared.values import SEATS", "SEATS") if direct else ("from shared import values", "values.SEATS")
    )
    rule.write_text(use + "\n" + rule.read_text().replace("mm(2_400), 2", f"mm(2_400), {name}"))
    assert "ok    swing.a" in run(garden, "check", ".")
    for args in PRIVATE:
        run(garden, *args)
    values.write_text(values.read_text() + '\nBAD: int = "text"\n')
    assert "assignment" in run(garden, "check", ".", code=1)


def test_ruff_only_sees_the_edit(garden: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import build

    run(garden, "check", ".")
    monkeypatch.chdir(garden)
    file = Path("rules/c.py")
    file.write_text("import os\n" + file.read_text())
    calls = []
    run_tool = subprocess.run

    def record(command: list[str | Path], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "--config" in command:
            calls.append([Path(p).name for p in command if str(p).endswith(".py")])
        return run_tool(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", record)
    _, batch = build.checking(Path("."), [], {})
    assert not batch.errors and calls == [["c.py"], ["c.py"]]
    assert "import os" not in file.read_text()


@pytest.mark.parametrize("tool", ["mypy", "ruff"])
def test_local_module_cannot_replace_checker(garden: Path, tool: str, monkeypatch: pytest.MonkeyPatch) -> None:
    rule = garden / "rules/a.py"
    fake = garden / f"{tool}.py"
    fake.touch()
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(garden), str(garden / "rules")]))
    bad = '\nN: int = "x"\n' if tool == "mypy" else "\ndef undocumented() -> None:\n    pass\n"
    rule.write_text(rule.read_text() + bad)
    expected = "assignment" if tool == "mypy" else "D103"
    assert expected in run(garden, "check", ".", code=1)
    assert not (garden / "target/try/.checked").exists()
    # A real import places the namesake in the checker's working directory too.
    fake.write_text("SEATS = 2\n")
    rule.write_text(f"from {tool} import SEATS\n" + rule.read_text().replace("mm(2_400), 2", "mm(2_400), SEATS"))
    [stop] = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert expected in stop["why"]


def test_example_constants_do_not_pull_in_python_only_imports(garden: Path) -> None:
    (garden / "shared").mkdir()
    (garden / "shared/__init__.py").write_text('try:\n    LEVEL = int("2400")\nexcept ValueError:\n    LEVEL = 0\n')
    rule = garden / "rules/a.py"
    source = rule.read_text().replace("mm(2_400)", "LID")
    rule.write_text("from shared import LEVEL\n" + source.replace("EXAMPLES =", "LID = mm(LEVEL)\nEXAMPLES ="))
    assert "ok    swing.a" in run(garden, "check", ".")
    assert not judge_both(garden, code=4)["stopped"]
    for args in PRIVATE:
        run(garden, *args)
    # Once the measurement reads the same constant, its source must be checked.
    rule.write_text(rule.read_text().replace("Measured(room(swing))", "Measured(room(swing) + LID - LID)"))
    assert "shared/__init__.py" in run(garden, "check", ".", code=1)


def test_checker_note_follows_compiler_error(garden: Path) -> None:
    file = garden / "rules/a.py"
    source = file.read_text().replace("swing.seats == 0", "float(swing.seats) ** 2 == 0")
    for n in (1, 2):
        file.write_text("from typing import reveal_type\n" + source + f"\ndef _note() -> None:\n    reveal_type({n})\n")
        result = invoke(garden, "check", ".")
        assert result.returncode == 1
        assert result.stderr.index("lox-compile:") < result.stderr.index("note: Revealed type")
        assert "Success:" not in result.stderr


@pytest.mark.parametrize(
    "binding",
    [
        pytest.param("def measure(level): return level", id="parameter"),
        pytest.param("def measure(bin):\n    level = bin.level\n    return level", id="assignment"),
        pytest.param("def measure(bins):\n    for level in bins:\n        use(level)", id="loop"),
        pytest.param("def measure(bins): return [level for level in bins]", id="comprehension"),
        pytest.param("def measure(bin):\n    with bin as level:\n        use(level)", id="with"),
        pytest.param("def measure(bin): return (level := bin.level) + level", id="walrus"),
        pytest.param("def measure(bin):\n    match bin:\n        case [level]: return level", id="match"),
        pytest.param("def measure(bin):\n    def level(): return bin.level\n    return level()", id="function"),
        pytest.param("def measure(level):\n    def read(): return level\n    return read()", id="closure"),
        pytest.param("def measure(bin):\n    global level\n    level = max(level, bin.level)", id="global"),
        pytest.param("def measure(bin): return [level for level in range(level)]", id="iterable"),
        pytest.param("def measure(bin):\n    def read(): return level\n    return read()", id="nested"),
        pytest.param("def measure(level=level): return level", id="default"),
    ],
)
def test_scope_of_example_import(binding: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The loader offers the same imports for every binding. The compiler decides which are used.
    from loxodrome.rules.sources import Sources

    monkeypatch.chdir(tmp_path)
    helper = Path("shared.py")
    helper.write_text("level = 800\n")
    rule = Path("fill.py")
    rule.write_text(f"from shared import level\n@rule('fill')\n{binding}\nEXAMPLES = [level]\n")
    sources = Sources("kinds")
    assert [s.path for s in sources.files(rule, typing=True)] == [rule, helper]
    assert [s.path for s in sources.files(rule)] == [rule, helper]


def test_example_import_and_measurement_local(tmp_path: Path) -> None:
    run(tmp_path, "init")
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared/__init__.py").write_text('try:\n    level = int("800")\nexcept ValueError:\n    level = 0\n')
    rule = tmp_path / "rules/bin_fill.py"
    text = "from shared import level\n" + rule.read_text().replace("mm(800)", "mm(level)", 1)
    rule.write_text(text.replace("return Measured(bin.level)", "level = bin.level\n    return Measured(level)"))
    assert "ok    bin.fill" in run(tmp_path, "check", ".")
    assert not judge_both(tmp_path, code=4)["stopped"]

    rule.write_text(text.replace("Measured(bin.level)", "Measured(bin.level if level == 800 else mm(1))"))
    why = "shared/__init__.py:1:1: leave errors alone"
    assert why in run(tmp_path, "check", ".", code=1)
    [stop] = judge_both(tmp_path)["stopped"]
    assert stop["rule"] == "bin.fill" and why in stop["why"]
