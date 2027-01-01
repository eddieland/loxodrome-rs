"""Separate changed decisions from changes that an author may intend."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.builds import _module
from loxodrome.rules.load import schema_at

from tests.clock import clock_from

PARK = Path("tests/park")
LOX = Path(".venv/bin/lox").resolve()


@pytest.fixture(scope="module", autouse=True)
def typescript() -> None:
    subprocess.run(["make", "-s", "--no-print-directory", "node_modules/.modules.yaml"], check=True)


def run(name: str, *args: str, status: int = 0) -> dict[str, Any]:
    command = [str(LOX), "fuzz", str(PARK / "rules" / name), "--json", *args]
    result = subprocess.run(command, text=True, capture_output=True)
    assert result.returncode == status, result.stdout + result.stderr
    assert "Building" in result.stderr
    return dict(json.loads(result.stdout)["rules"][0])


def test_omit_may_be_the_point() -> None:
    report = run("chute_surveys.py", "--seed", "17", "--cases", "4")
    [note] = report["advice"]
    assert note["check"] == "omit" and note["omitted"].endswith("].height")
    assert note["direction"] == "raised"
    assert set(note["keys"]) <= set(note["before"]["passed"])
    assert note["keys"] == compare.flips(note["before"], note["after"])
    assert note["keys"] and "example" not in note and "failure" not in report
    assert report["cases"] == 4
    # Asking whether a property is known lowers to the same read as using
    # it. An ordinary read alone must never disable the invariant.
    for name, asks in [("post_depth", True), ("chute_run", False)]:
        module = _module(PARK / f"rules/{name}.py")
        branches = core.Branches(schema_at(PARK).layout, module, [], name + ".py", 1)
        assert branches.asks_known() is asks


def run_copy(path: Path, source: str, *, text: bool = False, seed: int = 1) -> subprocess.CompletedProcess[str]:
    Path("target").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="target", prefix="fuzz_") as temp:
        root = Path(temp).resolve().relative_to(Path.cwd())
        (root / "rules").mkdir()
        shutil.copy(PARK / "schema.toml", root)
        shutil.copy(PARK / path.with_suffix(".toml"), root / "rules")
        (root / path).write_text(source.replace("tests.park.kinds", ".".join(root.parts) + ".kinds"))
        args = [] if text else ["--json"]
        return subprocess.run([LOX, "fuzz", root / path, "--seed", str(seed), *args], text=True, capture_output=True)


def missing_start(language: str, response: str, *, text: bool = False) -> subprocess.CompletedProcess[str]:
    """Give a private chute.run copy a different response to a missing height."""
    path = Path(f"rules/chute_run.{language}")
    source = (PARK / path).read_text()
    if response in ("silent", "both"):
        condition = "chute.geometry.start().height_um() is None"
        if response == "both":
            condition += " and chute.has_rail"
        source = source.replace("    also(", f"    if {condition}:\n        return Measured.nothing()\n    also(")
    if response != "silent":
        if language == "ts":
            start = "    return chute.geometry.heightAt(chute.start());"
            guard = "    if (chute.geometry.start().heightUm() === null) return mm(0);"
        else:
            start = "    return Measured(chute.geometry.height_at(chute.start()))"
            guard = "    if chute.geometry.start().height_um() is None:\n        return Measured(mm(0))"
        source = source.replace(start, guard + "\n" + start)
    return run_copy(path, source, text=text)


def test_gap_example_keeps_the_other_crossing() -> None:
    path = Path("rules/chute_surveys.py")
    source = (
        (PARK / path)
        .read_text()
        .replace("0 if chute.geometry.knows_height(at) else 1", "1 if chute.geometry.knows_height(at) else 0")
    )
    result = run_copy(path, source, seed=17)
    assert result.returncode == 1, result.stdout + result.stderr
    failure = json.loads(result.stdout)["rules"][0]["failure"]
    [key] = failure["keys"]
    pair, station = key.split("/")[1].split("#")
    assert "@" in pair and station == "0"
    assert f'no_verdict("{pair}#0", "missing_height")' in failure["example"]
    assert f'fails("{pair}#1",' in failure["example"]


@pytest.mark.parametrize("language", ["py", "ts"])
def test_missing_height_cannot_turn_a_finding_into_a_pass(language: str) -> None:
    result = missing_start(language, "zero")
    assert result.returncode == 1, result.stdout + result.stderr
    failure = json.loads(result.stdout)["rules"][0]["failure"]
    assert failure["check"] == "omit" and failure["proposed_gap"]
    [key] = failure["keys"]
    assert key in failure["actual"]["passed"]
    assert key in {f["key"] for f in failure["expected"]["findings"]}
    call = "no_verdict" if language == "py" else "noVerdict"
    assert f'{call}("{key.split("/")[1]}", "missing_height")' in failure["example"]


def test_silence_warns_that_a_fault_goes_unseen() -> None:
    result = missing_start("py", "silent")
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)["rules"][0]
    [note] = report["advice"]
    assert note["check"] == "omit" and note["direction"] == "unseen"
    assert note["keys"] and set(note["keys"]).isdisjoint(note["after"]["passed"])
    assert "example" not in note and "failure" not in report
    assert "a fault goes unseen when the value is missing" in missing_start("py", "silent", text=True).stdout


def test_earlier_omit_advice_does_not_hide_a_later_pass() -> None:
    result = missing_start("py", "both")
    assert result.returncode == 1, result.stdout + result.stderr
    report = json.loads(result.stdout)["rules"][0]
    note = report["advice"][0]
    assert note["check"] == report["failure"]["check"] == "omit"
    assert note["index"] < report["failure"]["index"]


def test_pass_must_be_new_and_on_the_same_key() -> None:
    a, b, c = "r/x@y#1", "r/x@y#2", "r/x@z"
    before = {"findings": [{"key": a}, {"key": b}], "passed": [b, c], "gaps": [], "not_in_data": {}}
    after = before | {"findings": [{"key": c}], "passed": [a, b]}
    assert compare.omissions(before, after) == ([a], [b], [c])


def test_rename_only_changes_presentation() -> None:
    report = run("post_passage.py", "--seed", "17")
    [note] = report["advice"]
    assert note["check"] == "ids" and "example" not in note
    assert compare.change(note["before"], note["after"], note["undo"]) == {"part": "presentation"}
    assert report["cases"] == 64


def test_rename_still_checks_every_verdict() -> None:
    # The first tied frame can now change a finding to a gap. Keep reporting it.
    report = run("post_clear.py", "--seed", "61", status=1)
    [note] = report["advice"]
    failure = report["failure"]
    assert note["index"] < failure["index"] and note["check"] == failure["check"] == "ids"
    assert failure["index"] == 32
    assert failure["actual"]["passed"] == failure["expected"]["passed"] == []
    assert failure["change"]["units"] == [["gap missing_link"], ["mm"]]
    assert failure["minimal"] and failure["example"]


def test_reduction_keeps_the_measurement_disagreement() -> None:
    # Deliberately depend on the first reverse link. Both orders must fail the limit.
    path = Path("rules/post_rope.py")
    source = (PARK / path).read_text().split("    line = rope(")[0].replace(", rope", "")
    result = run_copy(path, source + "    return Measured(meters(11) + post.carries[0].length())\n\nEXAMPLES = []\n")
    assert result.returncode == 1, result.stdout + result.stderr
    failure = json.loads(result.stdout)["rules"][0]["failure"]
    assert failure["check"] == "ids"
    assert failure["change"]["part"] == "measurement"
    actual, expected = (failure[side]["findings"] for side in ("actual", "expected"))
    assert len(actual) == len(expected) == 1
    assert actual[0]["measured"] != expected[0]["measured"]
    assert failure["minimal"] and failure["example"].startswith('Example("Fuzz ids seed 1')


def test_partner_and_limit_are_part_of_the_decision() -> None:
    def answer(key: str, limit: int) -> dict[str, Any]:
        finding = {"key": key, "subjects": [], "unit": "mm", "measured": 7, "limit": {"value": limit}}
        return {"findings": [finding], "gaps": [], "not_in_data": {}}

    undo = {"new": "a"}
    before = answer("pair/a@b", 10)
    assert compare.change(before, answer("pair/new@b", 10), undo) is None
    for after in [answer("pair/new@c", 10), answer("pair/new@b", 11)]:
        change = compare.change(before, after, undo)
        assert change and change["part"] != "presentation"


@pytest.mark.parametrize("language", ["py", "ts"])
def test_search_must_cover_the_declared_range(language: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    report = run("post_pair." + language, "--cases", "8")
    assert not list(tmp_path.iterdir())
    [search] = report["literals"]["numbers"]
    assert search["constant"] and search["line"] == 5 and search["count"] == 2
    assert search["accepted"] == [3]  # 1 m fails to cover the 1.5 m range.


@pytest.mark.skipif(os.name != "posix", reason="process groups and file locks")
@pytest.mark.parametrize("mode", ["cmd", "stream"])
def test_reference_timeout_ends_its_child(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    import fcntl

    monkeypatch.setenv("TMPDIR", str(tmp_path))
    marker = tmp_path / "running"
    child = tmp_path / "child.py"
    child.write_text(
        "import fcntl, os, time\n"
        f"with open({str(marker)!r}, 'w') as lock:\n"
        "    fcntl.flock(lock, fcntl.LOCK_EX)\n"
        "    print(os.getpid(), file=lock, flush=True)\n"
        "    time.sleep(30)\n"
        "    print('not ended', file=lock)\n"
    )
    parent = tmp_path / "parent.py"
    parent.write_text(f"import subprocess, sys\nsubprocess.run([sys.executable, {str(child)!r}])\n")
    # Hold the clock, and the worker at the start of the reference, until the child runs.
    monkeypatch.setenv("PYTHONPATH", clock_from(tmp_path, marker.name))
    with (tmp_path / "clock/sitecustomize.py").open("a") as file:
        file.write(f"""
import subprocess


class Started(subprocess.Popen):
    def __init__(self, args, **options):
        super().__init__(args, **options)
        while args[-1] == {str(parent)!r} and not time.monotonic() and self.poll() is None:
            time.sleep(0.01)


subprocess.Popen = Started
""")
    result = run(
        "chute_run.py",
        "--against",
        f'{mode}:{sys.executable} "{parent}"',
        "--reference-seconds",
        "30",
        "--seconds",
        "1",
        status=2,
    )
    assert parent.name in (result.get("incomplete") or result["error"])
    if sys.platform == "linux":
        with pytest.raises(ProcessLookupError):
            os.kill(int(marker.read_text()), 0)
    assert not list(tmp_path.glob("lox_fuzz_*"))
    with marker.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_each_rule_gets_a_share_and_unused_time_rolls_over(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from argparse import ArgumentParser

    from loxodrome.rules import fuzz

    monkeypatch.chdir(tmp_path)
    Path("rules").mkdir()
    for name in ("slow", "tiny", "z"):
        Path(f"rules/{name}.py").touch()
    shares = []

    def worker(file: Path, options: dict[str, Any]) -> tuple[dict[str, Any], float]:
        shares.append(options["seconds"])
        assert Path(options["work"]).is_dir()
        # The first rule uses its full share and the next needs only a second.
        return {"incomplete": "timeout"}, 1 if file.stem == "tiny" else options["seconds"]

    monkeypatch.setattr(fuzz, "_worker", worker)
    parser = ArgumentParser()
    fuzz.arguments(parser.add_subparsers())
    assert fuzz.run(parser.parse_args(["fuzz", ".", "--seconds", "12", "--json"])) == 2
    assert shares == [4, 4, 7]


def test_typescript_helper_can_take_the_list_of_posts() -> None:
    path = Path("rules/frame_posts.ts")
    source = (
        (PARK / path)
        .read_text()
        .replace(
            "export default rule",
            "function count(posts: readonly Post[]): number { return posts.length; }\n\nexport default rule",
        )
        .replace("frame.written(Frame.posts)", "count(frame.posts)")
    )
    result = run_copy(path, source)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["rules"][0]["cases"] == 64


def test_rename_explains_a_change_of_passing_partner() -> None:
    source = '''from loxodrome.rules import AtLeast, Example, Length, Measured, draw, emit, fails, meters, near, rule
from tests.park.kinds import Post

@rule("post.room", version=1, limit=AtLeast("min_room_mm", Length), reach=meters(3))
def room(post: Post) -> Measured:
    """Judge the first neighbour only."""
    for other in near(Post, post, meters(3)):
        emit(other, Measured(meters(2)))
        break
    return Measured.nothing()

EXAMPLES = [
    Example("Crowded", [draw(Post, "A", [(0, 0)]), draw(Post, "B", [(1, 0)])], fails("A@B", meters(1), at=(0, 0))),
]
'''
    path = Path("rules/post_room.py")
    result = run_copy(path, source, seed=17)
    assert result.returncode == 1, result.stdout + result.stderr
    failure = json.loads(result.stdout)["rules"][0]["failure"]
    assert failure["check"] == "ids"
    assert failure["expected"]["passed"] and failure["actual"]["passed"]
    # Even while the wrong example stops judge, fuzz records both partners.
    restored = compare.answers(failure["actual"], failure["undo"])
    assert restored["passed"] != sorted(failure["expected"]["passed"])
    assert "tied neighbours" in failure["hint"] and "--record-passes" in failure["hint"]
    for field in ("failure.actual.passed", "failure.undo", "failure.expected.passed"):
        assert failure["hint"].index(field) < failure["hint"].index("--record-passes")
    text = run_copy(path, source, text=True, seed=17)
    assert text.returncode == 1 and failure["hint"] in text.stdout
