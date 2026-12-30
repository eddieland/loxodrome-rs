"""One review applies to all references, including either end of a band."""

import json
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from tests.test_band import ROWS

PARK = Path("tests/park")
USE = Use(PARK)
SHARED = '[shared]\nversion=2\nwhy="crowded"\n'


def test_one_edit_changes_two_rules_and_a_local_choice_wins() -> None:
    with closing(Map.of_rows(USE.schema, json.loads((PARK / "three.json").read_text()))):
        for name, version in (("post.room", 4), ("post.clear", 5)):
            with closing(Judge(USE.schema, USE.rule(name))) as judge:
                judge.remember()
                assert judge.all().findings[0]["limit"]["value"] == 1500
                judge.lay(profile=SHARED.replace("version=2", "version=2.0") + "passage_mm=1900.0")
                assert judge.all().findings[0]["limit"]["value"] == 1900
                assert not judge.notes()
                judge.lay(
                    profile=SHARED + f'passage_mm=1900\n["{name}"]\nversion={version}\nwhy="local"\nmin_room_mm=1200'
                )
                assert judge.all().findings[0]["limit"]["value"] == 1200


@pytest.mark.parametrize("rounded", [True, False])
def test_shared_band_ends_still_need_a_gap_between_them(rounded: bool) -> None:
    rule = copy(USE.rule("chute.band"))
    rule.settings = 'severity="error"\nlevel_mm="passage_mm"\n[numbers]\nroom_mm="headroom_mm"'
    if not rounded:
        rule.settings += '\n[comparison]\nlevel_mm="exact"'
    with closing(Map.of_rows(USE.schema, ROWS)), closing(Judge(USE.schema, rule)) as judge:
        judge.lay(profile=SHARED + "passage_mm=1700\nheadroom_mm=2400")
        [finding] = judge.all().findings
        assert (finding["limit"]["value"], finding["limit"]["upper"]["value"]) == (1700, 2400)
        too_close = 1801 if rounded else 1800
        with pytest.raises(SchemaError, match="room_mm"):
            judge.lay(profile=SHARED + f"passage_mm=1800\nheadroom_mm={too_close}")
        assert judge.all().findings == [finding]
        if not rounded:
            judge.lay(profile=SHARED + "passage_mm=1800\nheadroom_mm=1801")
            assert not judge.all().findings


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
