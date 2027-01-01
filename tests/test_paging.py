"""LOX_PAGING=always in the package, which has an allocator of its own to install."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

LOX = Path(sys.executable).with_name("lox")
SCHEMA = """
crs = "OGC:CRS84"
name = "stages"
version = 1
[kind.Board]
about = "Where to start."
[kind.Board.geometry]
holds = "point"
required = true
about = "Where to pin the count."
[kind.Board.start]
link = "Stage"
about = "Where to enter."
[kind.Stage]
about = "One part of a route."
[kind.Stage.ahead]
links = "Stage"
about = "Next stages."
"""
RULE = '''
from loxodrome.rules import AtMost, Example, Measured, draw, fails, reachable, rule
from kinds import Board, Stage

@rule("board.count", version=1, limit=AtMost("max_count"))
def count(board: Board) -> Measured:
    """Count stages for this board."""
    return Measured(1 + len(reachable(board.start, lambda stage: stage.ahead)))

A = draw(Stage, "A", ahead=["B"])
EXAMPLES = [
    Example("Two", [draw(Board, "P", [(0, 0)], start="A"), A, draw(Stage, "B", ahead=["A"])],
            fails("P", 2, at=(0, 0))),
    Example("One", [draw(Board, "P", [(0, 0)], start="A"), draw(Stage, "A", ahead=[])]),
]
'''
# The buffers of the first run belong to the thread and outlive it. A child has only this thread.
FORK = """
import json, os, sys
from loxodrome.rules import core
*rule, large, small = sys.argv[1:]
def judge(rows):
    schema, module = rule
    return json.loads(core.judge_files(["--budgets", "budgets.toml", schema, rows, module], {}, False))
found = [judge(large)["findings"][0]["measured"]]
maps = [line for line in open("/proc/self/maps") if os.environ["TMPDIR"] in line]
assert not any(" rw-s " in line for line in maps), "a child would share a block of the run"
sys.stdout.flush()
child = os.fork()
if child == 0:
    os._exit(judge(small)["findings"][0]["measured"])
found.append(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]))
found.append(judge(small)["findings"][0]["measured"])
print(found)
"""


@pytest.fixture(autouse=True)
def folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LOX_PAGING", raising=False)


def lox(args: str, code: int, /, limits: str = "", **env: str) -> subprocess.CompletedProcess[str]:
    command = f"{limits} exec {shlex.quote(str(LOX))} {args}"
    result = subprocess.run(["sh", "-c", command], capture_output=True, text=True, env={**os.environ, **env})
    assert result.returncode == code, (args, result.stdout, result.stderr)
    return result


def test_a_paged_map_gets_the_same_answer(tmp_path: Path) -> None:
    lox("init", 0)
    if sys.platform != "linux" or sys.maxsize < 2**32:
        note = "note: The map stays in memory: only Linux on 64 bits can page.\n"
    else:
        kinds = subprocess.check_output(["stat", "-f", "-c", "%t", tmp_path, "/var/tmp"], text=True).splitlines()
        note = ""
        if not {"ef53", "58465342"}.intersection(kinds):
            note = (
                f"note: The map stays in memory: {tmp_path} is not on ext4 or xfs, "
                "/var/tmp is not on ext4 or xfs. Set TMPDIR or --spill DIR.\n"
            )
    for args in ("judge . --map map.json --json --record-passes", "judge . --map map.json --text"):
        usual, paged = lox(args, 4), lox(args, 4, LOX_PAGING="always", TMPDIR=str(tmp_path))
        assert paged.stdout == usual.stdout
        if note:
            assert paged.stderr.count(note) == 1
        assert paged.stderr.replace(note, "", 1) == usual.stderr
    assert "LOX_PAGING" in lox("judge . --map map.json --text", 2, LOX_PAGING="on").stderr


def test_a_note_never_hides_the_error() -> None:
    lox("init", 0)
    Path("bad.toml").write_text("nonsense = 1\n")
    usual = json.loads(lox("--json judge . --map map.json --profile bad.toml", 2).stdout)["cli"]["problems"]
    assert "nonsense" in usual[0]["message"]
    # With a limit for files the package says that it does not page.
    for limits in ("", "ulimit -f 20000;"):
        result = lox("--json judge . --map map.json --profile bad.toml", 2, limits, LOX_PAGING="always")
        assert json.loads(result.stdout)["cli"]["problems"] == usual
    Path("map.json").write_text('{"crs":"OGC:CRS84"')
    result = lox("--json judge . --map map.json", 3, "ulimit -f 20000;", LOX_PAGING="always")
    assert sys.platform != "linux" or "note: The map stays in memory" in result.stderr
    assert not any("stays in memory" in p["message"] for p in json.loads(result.stdout)["cli"]["problems"])


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux pages")
def test_a_child_can_judge_after_a_paged_run(tmp_path: Path) -> None:
    Path("schema.toml").write_text(SCHEMA)
    Path("rules").mkdir()
    Path("rules/count.py").write_text(RULE)
    Path("rules/count.toml").write_text('severity="error"\nmax_count=1\nwhy="Show the count"\n')
    Path("budgets.toml").write_text('["board.count"]\ntimes=5\nwhy="Many stages"\n')
    for name, size in (("large", 150_000), ("small", 5)):
        stages = [{"id": f"S{i}", "ahead": [f"S{(i + 1) % size}"]} for i in range(size)]
        board = [{"id": "P", "geometry": [0, 0], "start": "S0"}]
        Path(f"{name}.json").write_text(json.dumps({"crs": "OGC:CRS84", "board": board, "stage": stages}))
    lox("judge . --map small.json --json", 4)
    module, schema = next(Path("target").rglob("count.wasm")), next(Path("target").rglob("schema.json"))
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = {**os.environ, "LOX_PAGING": "always", "TMPDIR": str(scratch)}
    args = [sys.executable, "-c", FORK, schema, module, "large.json", "small.json"]
    result = subprocess.run(args, capture_output=True, text=True, env=env)
    assert (result.returncode, result.stdout) == (0, "[150000, 5, 5]\n"), result.stderr
