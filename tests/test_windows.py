"""A working snapshot can lose or gain a coverage claim even without row edits."""

from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.describe import typescript
from loxodrome.rules.load import Use
from loxodrome.rules.run import Covers, Judge, Live, Map

PARK = Use(Path("tests/park"))
CRS = "OGC:CRS84"
SHELL = [(-100000, -100000), (100000, -100000), (100000, 100000), (-100000, 100000)]
ROWS = {
    "crs": CRS,
    "post": [{"id": "P", "geometry": [99000, 0]}, {"id": "inner", "geometry": [0, 0]}],
    "net": [],
    "slide": [],
}


def test_a_header_only_edit_invalidates_empty_searches_and_counts() -> None:
    rules = [PARK.rule(name) for name in ("post.clear", "post.load", "post.room")]
    with closing(Map.of_rows(PARK.schema, ROWS)) as on:
        live = Live(on, rules)
        assert not live.outcome().gaps
        window: Covers = {"shell": SHELL, "incoming_m": {"frame.posts": 3}}
        live.change({"crs": CRS, "covers": window})
        expected = [("post.clear/P", "post"), ("post.load/P", "net"), ("post.room/P", "net")]
        assert [(g["key"], g["about"]) for g in live.outcome().gaps] == expected
        assert {g["reason"] for g in live.outcome().gaps} == {"outside_coverage"}
        with pytest.raises(SchemaError, match="covers"):
            live.change({"crs": CRS, "covers": {"shell": []}, "removed": ["P"]})
        live.change({"crs": CRS, "net": []})
        assert [(g["key"], g["about"]) for g in live.outcome().gaps] == expected
        live.change({"crs": CRS, "covers": {"shell": SHELL}})
        assert "post.load/inner" in [g["key"] for g in live.outcome().gaps]
        live.change({"crs": CRS, "covers": None})
        assert not live.outcome().gaps


def test_a_window_edit_cannot_replay_an_earlier_passing_target() -> None:
    slide = {"id": "S", "geometry": [[90000, 15000], [100000, 15000]], "posts": ["inner"]}
    with closing(Map.of_rows(PARK.schema, {**ROWS, "slide": [slide]})) as on:
        with closing(Judge(PARK.schema, PARK.rule("post.room"))) as judge:
            judge.remember()
            assert judge.all(record_passes=True).passed == ["post.room/P@S"]
            on.change({"crs": CRS, "covers": {"shell": SHELL}})
            for _ in range(2):
                result = judge.all(record_passes=True)
                assert [(g["key"], g["reason"]) for g in result.gaps] == [("post.room/P", "outside_coverage")]
                assert result.passed == []
            on.change({"crs": CRS, "covers": None})
            assert judge.all(record_passes=True).passed == ["post.room/P@S"]


def test_a_table_still_has_to_be_present_and_a_link_list_has_to_be_known() -> None:
    covers: Covers = {"shell": SHELL, "kinds": {"net": "world", "slide": "world"}}
    rows: dict[str, Any] = {**ROWS, "covers": covers}
    del rows["net"]
    with closing(Map.of_rows(PARK.schema, rows)) as on, closing(Judge(PARK.schema, PARK.rule("post.load"))) as judge:
        assert [g["reason"] for g in judge.all().gaps] == ["missing_table"] * 2
        on.change({"crs": CRS, "net": []})
        assert not judge.all().gaps
        slide = {"id": "S1", "geometry": [[0, 0], [100, 0]], "age_group": "toddlers"}
        on.change({"crs": CRS, "slide": [{**slide, "posts": ["P"]}, {**slide, "id": "S2"}]})
        assert [(g["reason"], g["about"]) for g in judge.all().gaps] == [("unknown_incoming", "S2")] * 2
        on.change({"crs": CRS, "slide": [{**slide, "id": "S2", "posts": []}]})
        assert not judge.all().gaps


def test_the_generated_header_names_concrete_tables_and_the_forward_property() -> None:
    types = typescript(PARK.schema)
    assert "covers?:" in types
    assert 'incoming_m?: Partial<Record<"frame.posts", number>>' in types
    kinds = next(line for line in types.splitlines() if "kinds?: Partial" in line)
    assert '"net"' in kinds and '"slide"' in kinds and '"frame"' not in kinds
