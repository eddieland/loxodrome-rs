"""Folder commands share checks and never judge stale or ambiguous builds."""

import json
import os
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
    assert "b.py" in checked and "swing.c" in checked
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


@pytest.mark.parametrize("colour", ["", "FORCE_COLOR", "CLICOLOR_FORCE"])
@pytest.mark.parametrize("problem", ["helper", "formatter", "lint"])
def test_validation_follows_the_bad_source(
    garden: Path, problem: str, colour: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("FORCE_COLOR", "CLICOLOR_FORCE"):
        monkeypatch.setenv(name, "1") if name == colour else monkeypatch.delenv(name, raising=False)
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
    assert stopped["file"] == "rules/b.py" and diagnostic in stopped["why"] and "\x1b" not in stopped["why"]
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
        result = invoke(garden, *command)
        assert result.returncode == 1, result
        if command[0] == "check":
            assert "ok    swing.c" in result.stdout
            assert "FAILS swing.a" in result.stdout and "FAILS swing.b" in result.stdout
            assert "ok    swing.a" not in result.stdout and "ok    swing.b" not in result.stdout
        assert "rules/a.py:" in result.stderr and "write `x * x`" in result.stderr
        assert "rules/b.py:" in result.stdout + result.stderr and "assignment" in result.stdout + result.stderr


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
    text = "from typing import Literal\n" + path.read_text() + "\nCOUNT = 1  # type: Literal[1]\n"
    path.write_text(text)
    checked = run(garden, "check", ".", code=1)
    assert path.read_text() == text  # Ruff would take the import for unused.
    assert "FAILS swing.a" in checked and "Literal" in checked and "ok    swing.b" in checked
    # Judge itself notices only the next time.
    for code in (4, 1):
        report = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=code))
    [stop] = report["stopped"]
    assert stop["rule"] == "swing.a" and "Literal" in stop["why"]


def test_check_repeats_selectors_in_order(garden: Path) -> None:
    checked = run(garden, "check", ".", "swing.b", "rules/a.py", "rules/b.py", "swing.b")
    assert [line.split()[1] for line in checked.splitlines()[1:]] == ["swing.b:", "swing.a:", "swing.b:", "swing.b:"]


def test_check_names_what_judge_would_rewrite(garden: Path) -> None:
    rules = [garden / f"rules/{name}.py" for name in "abc"]
    for file in rules[1:]:
        file.write_text("import os\n" + file.read_text())
    before = [file.read_text() for file in rules]
    for names, told in (((), "rules/b.py, rules/c.py"), (("swing.b",), "rules/b.py"), (("rules/a.py",), "")):
        result = invoke(garden, "check", ".", *names)
        assert result.returncode == 0 and result.stdout.count("ok   ") == (len(names) or 3), result
        assert ([line.split("rewrite ")[1].split(" to ")[0] for line in result.stderr.splitlines()]) == [told] * bool(
            told
        )
    assert [file.read_text() for file in rules] == before


def test_filtered_duplicate_is_a_setup_error(garden: Path) -> None:
    path = garden / "rules/c.py"
    path.write_text(path.read_text().replace("swing.c", "swing.a"))
    for name in ("swing.a", "rules/a.py", "swing.b"):
        assert run(garden, "check", ".", name, code=2) == ""
    output = run(garden, "check", ".", code=1).splitlines()
    assert output[1].startswith("FAILS rules/a.py: two rules are called swing.a")
    assert output[2].startswith("FAILS rules/c.py: two rules are called swing.a")
    assert output[3] == "ok    swing.b: 7 examples"


def test_dangling_rule_is_not_skipped(garden: Path) -> None:
    (garden / "rules/gone.py").symlink_to("../missing.py")
    checked = run(garden, "check", ".", code=1)
    assert "gone.py" in checked and checked.count("ok   ") == 3
    [stop] = json.loads(run(garden, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert stop["file"] == "rules/gone.py"


def test_check_against_release(garden: Path) -> None:
    """Everything the released command said is still there. Only the judge's refusals are new."""
    release = os.environ.get("LOX_011", "")
    if not release:
        pytest.skip("set LOX_011 to the absolute path of the released command")

    # The playground now uses m(), added after 0.1.1. Give both commands
    # the spelling they share, keeping every example and selector.
    for rule in (garden / "rules").glob("*.py"):
        text = rule.read_text().replace("fails, m, mm,", "fails, meters, mm,")
        rule.write_text(text.replace(" m(", " meters("))

    def compare(label: str, *args: str) -> None:
        def call(*cli: str) -> tuple[int, list[str]]:
            result = subprocess.run([*cli, "check", *args], cwd=garden, capture_output=True, text=True)
            return result.returncode, result.stdout.replace(" (after Ruff rewrites the file)", "").splitlines()

        (before, old), (after, new) = call(release), call(sys.executable, "-m", "loxodrome.rules.command")
        assert before == after and set(old) <= set(new), (label, args, old, new)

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
