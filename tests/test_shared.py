"""One review applies to all references, including either end of a band."""

import json
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import AtLeast, Length, SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from tests.test_band import ROWS

PARK = Path("tests/park")
USE = Use(PARK)
SHARED = '[shared]\nversion=2\nwhy="crowded"\n'


def test_one_edit_changes_two_rules_and_a_local_choice_wins() -> None:
    with closing(Map.of_rows(USE.schema, json.loads((PARK / "three.json").read_text()))):
        for name in ("post.room", "post.clear"):
            with closing(Judge(USE.schema, USE.rule(name))) as judge:
                judge.remember()
                assert judge.all().findings[0]["limit"]["value"] == 1500
                judge.lay(profile=SHARED + "passage_mm=1900")
                assert judge.all().findings[0]["limit"]["value"] == 1900
                assert not judge.notes()
                judge.lay(profile=SHARED + f'passage_mm=1900\n["{name}"]\nversion=4\nwhy="local"\nmin_room_mm=1200')
                assert judge.all().findings[0]["limit"]["value"] == 1200


def test_shared_band_ends_still_need_a_gap_between_them() -> None:
    rule = copy(USE.rule("chute.band"))
    rule.settings = 'severity="error"\nlevel_mm="passage_mm"\n[numbers]\nroom_mm="headroom_mm"'
    with closing(Map.of_rows(USE.schema, ROWS)), closing(Judge(USE.schema, rule)) as judge:
        judge.lay(profile=SHARED + "passage_mm=1700\nheadroom_mm=2400")
        [finding] = judge.all().findings
        assert (finding["limit"]["value"], finding["limit"]["upper"]["value"]) == (1700, 2400)
        with pytest.raises(SchemaError, match="room_mm"):
            judge.lay(profile=SHARED + "passage_mm=1800\nheadroom_mm=1801")
        assert judge.all().findings == [finding]


@pytest.mark.parametrize("change", ["unknown_mm=1", "passage_mm=2001", 'passage_mm="headroom_mm"', "passage_mm=1.5"])
def test_refuse_bad_shared_edits_even_if_unused(change: str) -> None:
    with pytest.raises(SchemaError):
        Judge(USE.schema, USE.rule("post.load"), SHARED + change)


def test_references_are_names_of_the_same_unit() -> None:
    rule = copy(USE.rule("post.load"))
    for key in ("passage_mm", "passage_mm + 1"):
        rule.settings = f'severity="error"\ncrowded_at="{key}"'
        with pytest.raises(SchemaError, match="passage_mm"):
            rule.said(USE.schema)


def test_only_support_lists_that_can_change_the_written_result_are_missing() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": [90000, 0]}],
        "net": [],
        "slide": [
            {"id": "A", "geometry": [[-9000, 9000], [9000, 9000]]},
            {"id": "B", "geometry": [[-9000, 9001], [9000, 9001]]},
            {"id": "C", "geometry": [[-9000, 15000], [9000, 15000]]},
            {"id": "D", "geometry": [[-9000, 16000], [9000, 16000]], "posts": ["Q"]},
            {"id": "E", "geometry": [[-9000, 16001], [9000, 16001]]},
        ],
    }
    with closing(Map.of_rows(USE.schema, rows)), closing(Judge(USE.schema, USE.rule("post.clear"))) as judge:
        judge.remember()
        for minimum, missing in [(1500, ["A", "B"]), (500, []), (1800, ["A", "B", "C"]), (1500, ["A", "B"])]:
            judge.lay(profile=SHARED + f"passage_mm={minimum}")
            outcome = judge.all(record_passes=True)
            assert not outcome.findings
            if missing:
                [gap] = outcome.gaps
                assert (gap["reason"], gap["about"], gap["missing"]) == ("missing_link", "A", missing)
                assert not outcome.passed
            else:
                assert not outcome.gaps
                assert outcome.passed == ["post.clear/P"]


def test_clearance_uses_the_written_unit_of_the_limit() -> None:
    rule = copy(USE.rule("post.clear"))
    rule.rule = copy(rule.rule)
    rule.rule.limit = AtLeast("min_room_m", Length)
    rule.settings = 'severity="error"\nmin_room_m=2\nwhy="Read the clearance in whole metres"'
    # About 0.66 m and 1.33 m. Either frame could be nearest, but both write 1 m.
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": [90000, 0]}],
        "slide": [{"id": "A", "geometry": [[-5000, 6000], [5000, 6000]]}],
        "net": [{"id": "B", "geometry": [[-5000, 12000], [5000, 12000]], "posts": ["Q"]}],
    }
    with closing(Map.of_rows(USE.schema, rows)), closing(Judge(USE.schema, rule)) as judge:
        outcome = judge.all()
        assert not outcome.gaps
        [finding] = outcome.findings
        assert (finding["subjects"], finding["measured"], finding["unit"]) == (["P"], 1, "m")
        assert finding["at"] == {"lon_ndeg": 0, "lat_ndeg": 0}
