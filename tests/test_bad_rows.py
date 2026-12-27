"""A broken row is never evidence of an empty list."""

import json
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map

PARK = Use(Path("tests/park"))


def test_an_unnamed_frame_can_still_change_a_count() -> None:
    data = json.loads(Path("tests/park/single.json").read_text())
    data["slide"].append(7)
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.load"))) as rule:
        assert on.problems[0]["row"] == 2
        assert rule.all().gaps[0]["subjects"][0] == "P"


def test_bad_edit_and_repair() -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    rules = [PARK.rule(name) for name in ("post.room", "post.load", "post.near")]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        live = Live(on, rules)
        first = live.outcome()
        assert not on.problems
        frame = rows["slide"][0]
        defects: list[dict[str, Any]] = [
            {"age_group": "misspelled"},
            {"heights_mm": [0]},
            {"posts": [1]},
            {"posts": ["gone"]},
            {"at": [[100_000_000_000, 0], [0, 1]]},
        ]
        for bad in defects:
            live.change({"slide": [{**frame, **bad}]})
            assert len(on.problems) == 1
            outcome = live.outcome()
            assert {g["rule"] for g in outcome.gaps} >= {"post.room", "post.load", "post.near"}
            assert not any(f["rule"] == "post.room" and f["subjects"][0] == "P@/%" for f in outcome.findings)
            live.change({"slide": [frame]})
            assert not on.problems
            assert vars(live.outcome()) == vars(first)


def test_an_edit_that_is_refused_is_atomic() -> None:
    rows = json.loads(Path("tests/park/single.json").read_text())
    with closing(Map.of_rows(PARK.schema, rows)) as on, closing(Judge(PARK.schema, PARK.rule("post.near"))) as rule:
        before = rule.all()
        with pytest.raises(SchemaError):
            on.change({"post": [7], "removed": ["S"], "slyde": []})
        assert not on.problems
        assert vars(rule.all()) == vars(before)


@pytest.mark.parametrize("reverse", [False, True])
def test_neither_copy_wins(reverse: bool) -> None:
    rows: dict[str, Any] = json.loads(Path("tests/park/single.json").read_text())
    rows["post"].append({"id": "P", "at": [[0, 0]]})
    if reverse:
        rows["post"].reverse()
    with closing(Map.of_rows(PARK.schema, rows)) as on, closing(Judge(PARK.schema, PARK.rule("post.near"))) as rule:
        assert [p["id"] for p in on.problems] == ["P", "P"]
        out = rule.all()
        assert not out.findings
        assert [(g["key"], g["about"]) for g in out.gaps] == [("post.near/S/P", "P")]
        on.change({"post": [{"id": "P", "at": [[10000, 10000]], "age_group": None}]})
        assert not on.problems
        assert rule.all().findings[0]["key"] == "post.near/S/P"


def test_duplicate_in_another_kind_and_both_reverse_lists() -> None:
    data = json.loads(Path("tests/park/three.json").read_text())
    data["net"] = [{**data["slide"][0], "posts": ["P@/%"]}]
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.load"))) as rule:
        assert {(p["kind"], p["id"]) for p in on.problems} == {("slide", "A@/%"), ("net", "A@/%")}
        assert [(g["subjects"][0], g["about"]) for g in rule.all().gaps] == [("P@/%", "A@/%"), ("Q", "A@/%")]


def test_the_missing_parent_cannot_select_a_passing_limit() -> None:
    data = {
        "units": {"net": {"tested_with": "kg"}},
        "corner": [{"id": "old", "part_of": None}, {"id": "path", "part_of": "old"}],
        "net": [{"id": "N", "at": [[0, 0], [1, 1]], "age_group": "all", "tested_with": 500, "corner": "path"}],
    }
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("net.tested"))) as rule:
        assert not rule.all().gaps
        on.change({"corner": [{"id": "old", "part_of": 7}]})
        gap = rule.all().gaps[0]
        assert (gap["subjects"][0], gap["about"]) == ("N", "old")


def test_known_location_rules_out_distant_searches() -> None:
    data = json.loads(Path("tests/park/three.json").read_text())
    data["slide"][0]["age_group"] = "unknown"
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.room"))) as rule:
        out = rule.all()
        assert [(g["subjects"][0], g["about"]) for g in out.gaps] == [("P@/%", "A@/%")]
        assert not out.findings
        on.change({"slide": [{"id": "A@/%", "posts": ["Q"]}]})
        assert {g["subjects"][0] for g in rule.all().gaps} == {"P@/%", "Q"}


def test_a_cross_kind_collision_has_one_job_with_all_link_occurrences() -> None:
    data = json.loads(Path("tests/park/three.json").read_text())
    data["net"] = [{**data["slide"][0], "posts": ["P@/%", "P@/%"]}]
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.near"))) as rule:
        assert len(on.problems) == 2
        gaps = [g for g in rule.all().gaps if g["subjects"][0] == "A@/%"]
        assert sorted(g["key"] for g in gaps) == [
            "post.near/A%40%2F%25/P%40%2F%25",
            "post.near/A%40%2F%25/P%40%2F%25",
            "post.near/A%40%2F%25/Q",
        ]
        assert all(g["reason"] == "bad_row" for g in gaps)


@pytest.mark.parametrize("tied", [False, True])
def test_only_the_read_prefix_of_a_search_is_needed(tied: bool) -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    closest, next_one = rows["slide"][:2]
    if tied:
        next_one["at"] = closest["at"]
    rules = [PARK.rule(name) for name in ("post.clear", "post.room")]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        live = Live(on, rules)
        before = live.outcome()
        [certain] = [f for f in before.findings if f["rule"] == "post.clear"]
        assert certain["subjects"] == ["P@/%", closest["id"]]
        live.change({"slide": [{**next_one, "age_group": "unknown"}]})
        assert live.outcome().findings == [certain]
        assert [(g["rule"], g["about"]) for g in live.outcome().gaps] == [("post.room", next_one["id"])]
        live.change({"slide": [next_one, {**closest, "age_group": "unknown"}]})
        assert not live.outcome().findings
        assert {g["rule"] for g in live.outcome().gaps} == {"post.clear", "post.room"}


def test_an_unknown_unit_costs_only_the_column() -> None:
    data = json.loads(Path("tests/park/single.json").read_text())
    net = {**data["slide"].pop(), "tested_with": 1, "corner": None}
    data.update(net=[net], units={"net": {"tested_with": "stones"}})
    with closing(Map.of_rows(PARK.schema, data)) as on:
        live = Live(on, [PARK.rule(name) for name in ("net.tested", "post.near")])
        [problem] = on.problems
        assert (problem["code"], problem["key"], problem["found"]) == (
            "invalid_unit",
            "schema.invalid_unit/S@tested_with",
            "stones",
        )
        assert [f["key"] for f in live.outcome().findings] == ["post.near/S/P"]
        assert [g["reason"] for g in live.outcome().gaps] == ["invalid_unit"]
        live.change({"units": {"net": {"tested_with": "kg"}}, "net": [net]})
        assert not on.problems and not live.outcome().gaps
        assert len(live.outcome().findings) == 2


def test_an_edit_restores_the_id_of_an_anonymous_row() -> None:
    rows = json.loads(Path("tests/park/single.json").read_text())
    rows["net"] = []
    slide = rows["slide"][0].copy()
    del rows["slide"][0]["id"]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        live = Live(on, [PARK.rule("post.near"), PARK.rule("post.load")])
        assert on.problems[0]["id"] is None
        live.change({"slide": [], "post": rows["post"]})
        assert on.problems and live.outcome().gaps
        live.change({"slide": [{**slide, "id": "T", "at": [[100, 0], [100, 20000]]}]})
        assert on.problems and live.outcome().gaps
        live.change({"slide": [slide], "removed": ["T"]})
        assert not on.problems and not live.outcome().gaps
        assert [f["key"] for f in live.outcome().findings] == ["post.near/S/P"]
