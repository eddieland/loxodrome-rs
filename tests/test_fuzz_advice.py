"""Separate changed decisions from changes that an author may intend."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.builds import _module
from loxodrome.rules.load import schema_at

PARK = Path("tests/park")
LOX = Path(".venv/bin/lox").resolve()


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
    assert note["keys"] == compare.flips(note["before"], note["after"])
    assert note["keys"] and "example" not in note and "failure" not in report
    assert report["cases"] == 4
    # Asking whether a property is known lowers to the same read as using
    # it. An ordinary read alone must never disable the invariant.
    for name, asks in [("post_depth", True), ("chute_run", False)]:
        module = _module(PARK / f"rules/{name}.py")
        branches = core.Branches(schema_at(PARK).layout, module, [], name + ".py", 1)
        assert branches.asks_known() is asks


@pytest.mark.parametrize("name", ["post_clear.py", "post_passage.py"])
def test_rename_only_changes_presentation(name: str) -> None:
    report = run(name, "--seed", "17")
    [note] = report["advice"]
    assert note["check"] == "ids" and "example" not in note
    assert compare.change(note["before"], note["after"], note["undo"]) == {"part": "presentation"}
    assert report["cases"] == 64


def test_rename_still_checks_every_verdict() -> None:
    report = run("post_clear.py", "--seed", "1", status=1)
    [note] = report["advice"]
    failure = report["failure"]
    assert note["index"] < failure["index"] and note["check"] == failure["check"] == "ids"
    assert failure["change"]["units"] == [["gap missing_link"], ["mm"]]
    assert failure["minimal"] and failure["example"]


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
    if language == "ts" and not Path("node_modules/typescript").is_dir():
        pytest.skip("TypeScript tools are installed by make types")
    report = run("post_pair." + language, "--cases", "8")
    assert not list(tmp_path.iterdir())
    [search] = report["literals"]["numbers"]
    assert search["constant"] and search["line"] == 5 and search["count"] == 2
    assert search["accepted"] == [3]  # 1 m fails to cover the 1.5 m range.


@pytest.mark.skipif(os.name != "posix", reason="process groups and file locks")
def test_reference_timeout_ends_its_child(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import fcntl

    monkeypatch.setenv("TMPDIR", str(tmp_path))
    marker = tmp_path / "running"
    child = tmp_path / "child.py"
    child.write_text(
        "import fcntl, time\n"
        f"with open({str(marker)!r}, 'w') as lock:\n"
        "    fcntl.flock(lock, fcntl.LOCK_EX)\n"
        "    time.sleep(30)\n"
    )
    parent = tmp_path / "parent.py"
    parent.write_text(f"import subprocess, sys\nsubprocess.run([sys.executable, {str(child)!r}])\n")
    result = run("chute_run.py", "--against", f'cmd:{sys.executable} "{parent}"', "--seconds", "1", status=2)
    assert result.get("incomplete") or result.get("error")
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
