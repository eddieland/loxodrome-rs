"""Both edges belong to one reading and to the same possible place."""

from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.check import check
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

PARK = Path("tests/park")
USE = Use(PARK, only=PARK / "rules/chute_clearance.py")
RULE = USE.rule("chute.clearance")
PROFILE = '["chute.clearance"]\nversion=1\nwhy="review"\n'
ROWS = {
    "crs": "OGC:CRS84",
    "chute": [
        {"id": "A", "geometry": [[-9000, 0, 2000], [9000, 0, 2000]]},
        {"id": "B", "geometry": [[0, -9000, 0], [0, 9000, 0]]},
    ],
}


@pytest.mark.parametrize(
    ("remove", "name"), [("One level", "level_mm"), ("Above", "level_mm"), ("Below", "room_mm"), ("Room", "room_mm")]
)
def test_each_edge_needs_both_examples(remove: str, name: str) -> None:
    changed = copy(RULE)
    changed.examples = [e for e in RULE.examples if e.name != remove]
    assert any(name in error for error in check(USE.schema, changed))


@pytest.mark.parametrize(
    "change",
    [
        "room_mm=4001",
        "level_mm=499",
        "level_mm=2000\nroom_mm=2001",
        "level_mm=2000\nroom_mm=2000",
        "level_mm=2100\nroom_mm=2000",
        "except=[{where={staffed=false},level_mm=2300},{where={has_rail=true},room_mm=2200}]",
        'except=[{where={staffed=false,corner="north"},level_mm=2300},{where={staffed=false,corner="court"},room_mm=2200}]',
    ],
)
def test_a_profile_cannot_empty_the_band(change: str) -> None:
    with closing(Judge(USE.schema, RULE)) as judge, pytest.raises(SchemaError, match="level_mm|room_mm"):
        judge.lay(profile=PROFILE + change)


def test_each_inner_place_can_choose_a_different_whole_band() -> None:
    profile = (
        PROFILE
        + """except = [
      {where={staffed=false,corner="court"},level_mm=2300,room_mm=3000},
      {where={staffed=false,corner="north"},level_mm=1000,room_mm=2000},
      {where={staffed=false,corner=false},level_mm=1000,room_mm=2100},
    ]"""
    )
    with closing(Judge(USE.schema, RULE)) as judge:
        judge.lay(profile=profile)


def test_keep_the_pair_even_when_the_exception_is_unknown() -> None:
    with closing(Map.of_rows(USE.schema, ROWS)), closing(Judge(USE.schema, RULE)) as judge:
        judge.remember()
        [finding] = judge.all().findings
        limit = finding["limit"]
        assert limit["name"] == "level_mm" and limit["value"] == 1200
        assert limit["upper"] == {"name": "room_mm", "value": 2800, "where": {"staffed": "true"}}
        assert limit["certain"] and not limit["alternatives"]
        judge.lay(profile=PROFILE + "level_mm=2100")
        assert [g["reason"] for g in judge.all().gaps] == ["missing_value"]
        # 2000 passes above one band and below the other. Mixing ends invents a failure.
        judge.lay(profile=PROFILE + "level_mm=2100\nexcept=[{where={staffed=true},room_mm=1900}]")
        result = judge.all()
        assert not result.findings and not result.gaps
