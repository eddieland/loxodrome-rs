"""Review a park rule on the same rows, with and without retaining its measurements."""

import json
import sys
from copy import copy
from pathlib import Path
from typing import Any

import pytest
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
    assert [(g["subject"], g["reason"]) for g in said["gaps"]] == [("f", "missing_value"), ("i", "missing_height")]


@pytest.mark.parametrize("limit", ["max_start_mm", "max_end_mm"])
def test_each_limit_needs_its_own_edge_and_failure(limit: str) -> None:
    for remove in ["At both limits", "High exit" if limit == "max_end_mm" else "High platform"]:
        changed = copy(RULE)
        changed.examples = [e for e in RULE.examples if e.name not in (remove, "Both high")]
        errors = check(USE.schema, changed)
        assert any(limit in error or (remove == "At both limits" and "exactly at" in error) for error in errors), errors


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
        data.change({"removed": ["c"]})
        assert all(f["subjects"] != ["c"] for f in running.all().findings)
        assert len(calls) == 3 * count - 1
    finally:
        data.close()
        running.close()


if __name__ == "__main__":
    print(json.dumps(judge(USE, RIDES, sys.stdin.read())))
