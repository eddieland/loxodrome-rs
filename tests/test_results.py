"""Answers from the invented park. Also the interpreted oracle for tests/results.mjs."""

import json
import math
import sys
from copy import copy
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import Measured, NoVerdict, SchemaError, emit, mm
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map

from example.judge import judge
from tests.park.kinds import Post

PARK = Path("tests/park")
USE = Use(PARK)
USE.rules = [USE.rule(name) for name in ("post.near", "post.room", "chute.grade")]
ROWS = json.loads((PARK / "results.json").read_text())
PROFILE = (PARK / "room.toml").read_text()


def report(profile: str = "") -> dict[str, Any]:
    return judge(USE, ROWS, profile)


def test_single_finding_report_has_the_bytes_from_main() -> None:
    use = copy(USE)
    use.rules = [use.rule("post.near")]
    old = "a0f35b9c8d5d3f490ccd5a17869018b74b367b74736a0811e2d6fd4310bfc3c3"
    said = judge(use, json.loads((PARK / "single.json").read_text()))
    assert sha256(json.dumps(said).encode()).hexdigest() == old


def test_both_ends_survive_the_same_uncertainty() -> None:
    gaps = [gap for gap in report()["gaps"] if gap["rule"] == "post.near"]
    assert [(g["key"], g["subjects"], g["subject"], g["reason"]) for g in gaps] == [
        ("post.near/L/R", ["L", "R"], "L", "missing_value"),
        ("post.near/L/T", ["L", "T"], "L", "missing_value"),
    ]


def test_one_call_can_give_two_findings_and_replace_them_on_edit() -> None:
    live = Live(Map.of_rows(USE.schema, ROWS), [USE.rule("post.room")])
    a, b = live.outcome().findings
    assert [a["key"], b["key"]] == ["post.room/P/A", "post.room/P/B"]
    assert [a["subjects"], b["subjects"]] == [["P", "A"], ["P", "B"]]
    assert a["measured"] < b["measured"] and a["at"] != b["at"]
    assert a["shown"] == b["shown"] == {"post": {"lat_ndeg": 0, "lon_ndeg": 0}}
    moved = {**ROWS["slide"][0], "at": [[25000, -10000], [25000, 10000]]}
    live.change({"slide": [moved]})
    assert live.outcome().findings == [b]
    live.change({"slide": ROWS["slide"][::-1]})
    assert live.outcome().findings == [a, b]
    live.on.close()


def test_only_the_local_calculation_is_lost() -> None:
    said = report()
    assert not said["stopped"]
    assert [(g["subjects"], g["reason"]) for g in said["gaps"] if g["rule"] == "chute.grade"] == [
        (["upright"], "arithmetic"),
        (["wet"], "cannot_measure"),
    ]
    assert [f["key"] for f in said["findings"] if f["rule"] == "chute.grade"] == ["chute.grade/steep"]


def test_profile_changes_comparison_and_keeps_measurements() -> None:
    def room(profile: str) -> list[dict[str, Any]]:
        return [f for f in report(profile)["findings"] if f["rule"] == "post.room"]

    normal, busy = room(""), room(PROFILE)
    assert len(normal) == 2 and len(busy) == 3
    assert busy[2]["key"] == "post.room/P/C"
    assert [f["limit"]["value"] for f in busy] == [1800] * 3
    assert [dict(f, limit=None) for f in busy[:2]] == [dict(f, limit=None) for f in normal]


@pytest.mark.parametrize(
    "problem", ["domain", "declined", "broken", "fake_domain", "fake_zero", "twice", "mixed", "wrong_type"]
)
def test_a_partial_answer_never_survives(problem: str) -> None:
    def partial(post: Post) -> Measured:
        emit(post, Measured(mm(1)))
        if problem == "domain":
            return Measured(mm(math.sqrt(-1)))
        if problem == "declined":
            raise NoVerdict("cannot_measure", post)
        if problem == "broken":
            raise ValueError("bad rule")
        if problem == "fake_zero":
            raise ZeroDivisionError("division by zero")
        if problem == "fake_domain":
            raise ValueError("math domain error")
        if problem == "twice":
            emit(post, Measured(mm(2)))
        if problem == "wrong_type":
            emit(post, Measured(2))
        return Measured(mm(2))

    rule = copy(USE.rule("post.room"))
    rule.judge = partial
    on = Map.of_rows(USE.schema, {"post": ROWS["post"][:1]})
    one = Judge(USE.schema, rule)
    if problem in {"domain", "declined"}:
        out = one.all()
        assert not out.findings
        assert [g["reason"] for g in out.gaps] == ["arithmetic" if problem == "domain" else "cannot_measure"]
    else:
        with pytest.raises(SchemaError):
            one.all()
        assert not one.said()[0].findings
    one.close()
    on.close()


def test_arrow_report_preserves_both_shapes() -> None:
    pytest.importorskip("pyarrow")
    tables = pytest.importorskip("loxodrome.ext.tables")
    on = Map.of_rows(USE.schema, ROWS)
    one = Judge(USE.schema, USE.rule("post.near"))
    out = one.all()
    rows = tables.to_arrow(out, geometry=True).to_pylist()
    for row, original in zip(rows, out.findings + out.gaps, strict=True):
        assert (row["key"], row["subjects"]) == (original["key"], original["subjects"])
        if row["status"] == "gap":
            assert row["subject"] == row["subjects"][0]
            assert row["measured"] is None and row["geometry"] is None
    one.close()
    on.close()


if __name__ == "__main__":
    print(json.dumps(report(PROFILE if len(sys.argv) > 1 else "")))
