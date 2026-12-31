"""Review a park rule on the same rows, with and without retaining its measurements."""

import json
import subprocess
import sys
from collections.abc import Callable
from copy import copy
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import Length, also, mm, setting
from loxodrome.rules.check import check
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from example.judge import judge

PARK = Path("tests/park")
USE = Use(PARK, only=PARK / "rules/chute_run.py")
RIDES = json.loads((PARK / "rides.json").read_text())
RULE = USE.rule("chute.run")
PROFILE = '["chute.run"]\nversion=1\nwhy="review"\n'


def test_the_first_certain_limit_wins() -> None:
    said = judge(USE, RIDES)
    assert not said["stopped"]
    assert [(f["subjects"], f["limit"]["name"], f["measured"]) for f in said["findings"]] == [
        (["b"], "max_start_mm", 2001),
        (["c"], "max_end_mm", 301),
        (["g"], "max_end_mm", 451),
    ]
    assert [(g["subjects"][0], g["reason"]) for g in said["gaps"]] == [("f", "missing_value"), ("i", "missing_height")]


@pytest.mark.parametrize("limit", ["max_start_mm", "max_end_mm"])
def test_each_limit_needs_its_own_edge_and_failure(limit: str) -> None:
    for remove in ["At both limits", "High exit" if limit == "max_end_mm" else "High platform"]:
        changed = copy(RULE)
        changed.examples = [e for e in RULE.examples if e.name not in (remove, "Both high")]
        errors = check(USE.schema, changed)
        assert any(limit in error or (remove == "At both limits" and "exactly at" in error) for error in errors), errors


def test_try_reports_the_broken_limit_and_never_calls_a_gap_a_pass() -> None:
    tried = json.loads(
        subprocess.check_output(
            [".venv/bin/lox", "try", PARK / "rules/chute_run.py", "--map", PARK / "rides.json", "--json"]
        )
    )
    assert "wrong" not in tried
    assert tried["map"]["no_verdict"] == 2
    named = {line[0]: line[2] for line in tried["map"]["fail"]}
    assert named == {
        "b": "2000 mm (max_start_mm, possibly also max_end_mm)",
        "c": "300 mm (max_end_mm)",
        "g": "450 mm (max_end_mm)",
    }
    assert all(line[0] not in {"f", "i"} for line in tried["map"]["nearly_fail"])


def test_a_certain_failure_wins_over_an_unknown_exit_limit() -> None:
    ride = json.loads(json.dumps(RIDES["chute"][5]))
    ride["geometry"][0][2], ride["geometry"][1][2] = 2001, 301
    said = judge(USE, {"crs": "OGC:CRS84", "chute": [ride]})
    assert not said["gaps"]
    assert [finding["limit"]["name"] for finding in said["findings"]] == ["max_start_mm"]


def invalid_exit() -> None:
    # Exercise also's own check, even though constructors reject NaN.
    bad = mm(0)
    bad._base = float("nan")
    also("max_end_mm", bad)


def repeat_exit() -> None:
    also("max_end_mm", mm(1))
    also("max_end_mm", mm(2))


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        (lambda: setting("min_runs_mm", Length), "min_runs_mm"),
        (lambda: setting("min_run_mm"), "Length"),
        (lambda: setting("max_end_mm", Length), "also"),
        (lambda: also("min_run_mm", mm(1)), "setting"),
        (lambda: also("max_end_mm", 500), "Length"),
        (
            invalid_exit,
            "Supply a finite number for the additional reading max_end_mm",
        ),
        (repeat_exit, "repeated"),
    ],
)
def test_inputs_and_limits_have_distinct_roles(operation: Callable[[], object], message: str) -> None:
    loaded = copy(RULE)

    def invalid(*things: Any) -> Any:
        operation()
        return RULE.judge(*things)

    loaded.judge = invalid
    data = Map.of_rows(USE.schema, RIDES)
    running = Judge(USE.schema, loaded)
    try:
        with pytest.raises(SchemaError, match=message):
            running.all()
    finally:
        data.close()
        running.close()


def test_review_calls_only_when_an_input_changes() -> None:
    loaded = copy(RULE)
    calls = []

    def counted(*things: Any) -> Any:
        calls.append(1)
        return RULE.judge(*things)

    loaded.judge = counted
    data = Map.of_rows(USE.schema, RIDES)
    running = Judge(USE.schema, loaded)
    running.remember()
    count = len(RIDES["chute"])
    try:
        for choice, runs in [
            ("", 1),
            ("max_start_mm=2100", 1),
            ("max_end_mm=280", 1),
            ("except=[{where={staffed=false},max_end_mm=270}]", 1),
            ("min_run_mm=700", 2),
            ("min_run_mm=700\nmax_end_mm=280", 2),
        ]:
            profile = PROFILE + choice
            running.lay(profile=profile)
            said = running.all()
            assert len(calls) == runs * count
            fresh = Judge(USE.schema, RULE, profile)
            try:
                assert vars(said) == vars(fresh.all())
                assert running.notes() == fresh.notes()
            finally:
                fresh.close()
        with pytest.raises(SchemaError, match="max_end_mm"):
            running.lay(profile=PROFILE + "max_end_mm=900")
        assert vars(running.all()) == vars(said)
        data.change({"crs": "OGC:CRS84", "removed": ["c"]})
        assert all(f["subjects"] != ["c"] for f in running.all().findings)
        assert len(calls) == 3 * count - 1
    finally:
        data.close()
        running.close()


@pytest.mark.parametrize(
    ("choice", "problem"),
    [
        ("max_edn_mm=300", "max_edn_mm"),
        ("min_run_mm=499", "min_run_mm"),
        ("except=[{where={staffed=true},min_run_mm=700}]", "min_run_mm"),
        ("except=[{where={staffed=true},max_end_mm=501}]", "max_end_mm"),
        ('except=[{where={staffed="false"},max_end_mm=200}]', "staffed"),
        ("except=[{any=[{has_rail=true},{has_rail=true}],max_end_mm=300}]", "two exceptions"),
    ],
)
def test_bad_profile_names_the_problem(choice: str, problem: str) -> None:
    with pytest.raises(SchemaError, match=problem):
        Judge(USE.schema, RULE, PROFILE + choice)


def test_profile_notes_spell_the_flag_as_it_is_written() -> None:
    said = judge(USE, RIDES, PROFILE + "max_end_mm=280")
    assert any("staffed = true" in note["text"] for note in said["notes"])


def test_an_exception_alone_still_belongs_to_a_version() -> None:
    choice = '["chute.run"]\nwhy="winter"\nexcept=[{where={staffed=true},max_end_mm=200}]\n'
    with pytest.raises(SchemaError, match="version"):
        Judge(USE.schema, RULE, choice)
    with pytest.raises(SchemaError, match="Update the profile.*version 2"):
        Judge(USE.schema, RULE, choice + "version=2")


if __name__ == "__main__":
    print(json.dumps(judge(USE, RIDES, sys.stdin.read())))
