"""Which files an answer leaves out: every kind of source beside every kind of module, in both commands.

Rule `a` passes. Rule `b` is the other one, and each fault of it once gave a
bare Pass. What has to be named is worked out here, not read from a program.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

import pytest

LOX = Path(sys.executable).with_name("lox")
RUST = Path("target/debug/lox-rs").resolve()

RULE = """from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule

from place.kinds import Bin


@rule("bin.ID", version=1, severity="error", limit=AtMost("max_mm", Length, value=LIMIT, why="Shut the lid."))
def lid(bin: Bin) -> Measured:
    \"\"\"Is the bin too full?\"\"\"
    return Measured(bin.level)


EXAMPLES = [Example("Over", [draw(Bin, "X", [(0, 0)], level=mm(950))], fails("X", mm(950), at=(0, 0)))]
"""
# The depth is 801 mm, so a limit of 900 passes and one of 800 is a finding.
RULES = {"fill": ("fill", 900), "same": ("fill", 800), "other": ("other", 900)}
SOURCES = ("none", "good", "gone", "broken", "other", "same")
MODULES = ("none", "good", "stale", "measurements", "unreadable")
PYTHON = ("broken", "other", "same")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[str, bytes]]:
    assert RUST.is_file(), "Run make cli-bin first"
    folder = tmp_path_factory.mktemp("built")
    use = folder / "place"
    use.mkdir()
    subprocess.run([LOX, "init"], cwd=use, check=True, capture_output=True)
    (use / "rules/bin_fill.py").unlink()
    found = {}
    for name, (id, limit) in RULES.items():
        file = use / f"rules/{name}.py"
        file.write_text(RULE.replace("ID", id).replace("LIMIT", str(limit)))
        subprocess.run([LOX, "compile", f"place/rules/{name}.py", "--out", f"{name}.wasm"], cwd=folder, check=True)
        found[name] = file.read_text(), (folder / f"{name}.wasm").read_bytes()
        file.unlink()
    found["schema"] = (use / "schema.toml").read_text(), b""
    return found


def _measurements() -> bytes:
    """An empty WebAssembly module that says it holds a measurement."""
    name, said = b"measures", b'{"edition":1,"measures":{"depth":{}}}'
    body = bytes([len(name)]) + name + said
    return b"\0asm\1\0\0\0" + bytes([0, len(body)]) + body


def _place(root: Path, source: str, module: str, built: dict[str, tuple[str, bytes]]) -> str | None:
    """Write the folder. Give back the id that the module of `b` says, if it says one."""
    rules = root / "place/rules"
    rules.mkdir(parents=True)
    (root / "place/schema.toml").write_text(built["schema"][0])
    (root / "map.json").write_text(
        '{"crs":"OGC:CRS84","units":{"bin":{"level":"mm"}},"bin":[{"id":"B","geometry":[0,0],"level":801,"open_top":false}]}'
    )
    (root / "chosen.wasm").write_bytes(built["fill"][1])
    (rules / "a.wasm").write_bytes(built["fill"][1])
    (rules / "a.ts").write_text("")
    if source == "good":
        (rules / "b.ts").write_text("")
    elif source == "gone":
        (rules / "b.ts").symlink_to("nowhere")
    elif source == "broken":
        (rules / "b.py").write_text("raise SystemExit(0)\n" + built["same"][0])
    elif source != "none":
        (rules / "b.py").write_text(built[source][0])
    if module == "unreadable":
        (rules / "b.wasm").symlink_to("nowhere")
    elif module == "measurements":
        (rules / "b.wasm").write_bytes(_measurements())
    elif module != "none":
        # A stale one still says what an older source did.
        says = "same" if (source in ("same", "broken")) == (module == "good") else "other"
        (rules / "b.wasm").write_bytes(built[says][1])
        return RULES[says][0]
    return None


def _expected(command: str, chosen: bool, source: str, module: str, says: str | None) -> tuple[bool, set[str]]:
    """Whether lox answers, and what it then has to name."""
    is_python, is_foreign = source in PYTHON, source in ("good", "gone")
    left = {"b.wasm"} if module == "unreadable" else set()
    # Only its own module can stand for a source in TypeScript.
    if is_foreign and not says:
        left.add("b.ts")
    if command == "explain":
        if source == "broken":
            left.add("b.py")
        shares = source in ("same", "broken") or (is_foreign and says == "fill")
        return chosen or not shares, left
    if command == "find":
        # It takes a module before the source in Python, whatever it holds.
        is_module = module not in ("none", "unreadable")
        if is_python and is_module:
            left.add("b.py")
        shares = says == "fill" or (not is_module and source in ("same", "broken"))
        return not shares, left
    # Report judges a rule in Python itself. Nothing in it then speaks of an id that only an old module says.
    if source == "same" and says == "other":
        left.add("b.wasm")
    # Otherwise it needs a module, and the host opens measurements only if they can run.
    needs = source == "good" and module in ("none", "unreadable")
    shares = source in ("same", "broken") or (is_foreign and says == "fill")
    return not (shares or needs) and (is_python or module != "measurements"), left


def _run(program: Path, root: Path, line: list[str]) -> subprocess.CompletedProcess[str]:
    hidden = ("CLAUDECODE", "CODEX_THREAD_ID", "GEMINI_CLI", "LOX_OUTPUT", "OPENCODE", "PYTHONUNBUFFERED")
    env = {name: value for name, value in os.environ.items() if name not in hidden}
    return subprocess.run([program, *line], cwd=root, env=env, capture_output=True, text=True, timeout=100)


def _left(done: subprocess.CompletedProcess[str]) -> set[str]:
    found = json.loads(done.stdout).get("left_out", {}).get("files", [])
    assert found == sorted(found)
    return {re.sub("^place/rules/", "", file) for file in found}


def _lines(root: Path) -> Iterator[tuple[str, bool, list[str]]]:
    explain = ["--json", "explain", "bin.fill/B", "place", "--map", "map.json"]
    yield "explain", False, explain
    yield "explain", True, [*explain, "--rule", "chosen.wasm"]
    yield "find", False, ["--json", "find", "place", "Bin"]
    yield (
        "report",
        False,
        ["--json", "report", "place", "--map", "map.json", "--out", f"{root.name}.html", "--time", "now"],
    )


@pytest.mark.parametrize("source", SOURCES)
def test_every_file_is_looked_at_or_named(built: dict[str, tuple[str, bytes]], tmp_path: Path, source: str) -> None:
    def check(module: str, at: int) -> None:
        root = tmp_path / f"{module}-{at}"
        says = _place(root, source, module, built)
        command, chosen, line = list(_lines(root))[at]
        context = source, module, line
        answers, expected = _expected(command, chosen, source, module, says)
        lox = _run(LOX, root, line)
        page = root / f"{root.name}.html"
        python_page = page.read_bytes() if page.exists() else b""
        assert "Traceback" not in lox.stderr, context
        # Report sets both of two rules with one id aside, which is no pass either.
        assert (lox.returncode in (0, 4)) == answers, (context, lox.stderr)
        if answers or json.loads(lox.stdout).get("left_out"):
            assert _left(lox) == expected, context
        # Without its interpreter lox-rs judges no folder with rules in Python.
        is_python = source in PYTHON
        no_module = module in ("none", "unreadable")
        refuses = {
            "explain": is_python and not chosen,
            "find": module == "unreadable" or (is_python and no_module),
            "report": is_python or module == "unreadable" or (source in ("good", "gone") and no_module),
        }[command]
        rust = _run(RUST, root, line)
        assert (rust.returncode == 2 and not answers) or refuses == (rust.returncode == 2), (context, rust.stderr)
        if refuses:
            return
        assert rust.returncode == lox.returncode, (context, rust.stderr)
        if chosen and is_python:
            # It cannot load b.py to see that the rule is another one.
            assert _left(rust) == expected | {"b.py"}, context
            assert json.loads(rust.stdout)["status"] == json.loads(lox.stdout)["status"] == "pass"
            return
        assert rust.stdout == lox.stdout, context
        assert rust.stderr == lox.stderr, context
        assert python_page == (page.read_bytes() if page.exists() else b""), context

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda pair: check(*pair), product(MODULES, range(4))))


def test_the_text_names_them_too(built: dict[str, tuple[str, bytes]], tmp_path: Path) -> None:
    """The two cases that were a bare Pass, as a person sees them."""
    for name, source, module, more in (
        ("one", "broken", "none", ["--rule", "chosen.wasm"]),
        ("two", "good", "measurements", []),
    ):
        root = tmp_path / name
        _place(root, source, module, built)
        file = "place/rules/b.py" if source == "broken" else "place/rules/b.ts"
        for program in (LOX, RUST):
            line = ["explain", "bin.fill/B", "place", "--map", "map.json", "--text", *more]
            said = _run(program, root, line).stdout
            assert said.startswith("Pass") and said.count(f"Warning · Left out: {file}. This answer") == 1
    shutil.copy(root / "chosen.wasm", root / "place/rules/a.wasm")
    for line in (["find", "place", "Bin"], ["find", "place", "Slide"]):
        one, two = (_run(program, root, line) for program in (LOX, RUST))
        assert one.stdout == two.stdout and one.stdout.endswith("with make in a checkout.\n")
