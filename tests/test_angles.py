"""Plan turns use the two rays at the corner, in drawing order."""

import json
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import AtMost, NoVerdict, SchemaError, core, line_through
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from example.judge import judge
from tests.park.kinds import Angle, Chute, angle_between, turn_deg, turns

PARK = Path("tests/park")
BENDS = json.loads((PARK / "bends.json").read_text())
USE = Use(PARK, only=PARK / "rules/chute_bend.py")


def test_direction_difference() -> None:
    for before, after, signed in [(359, 1, 2), (1, 359, -2), (0, 180, 180), (180, 0, 180), (10, 10, 0)]:
        assert turn_deg(before, after) == signed
        assert angle_between(before, after) == Angle(abs(signed), "deg")
    assert angle_between(0, 0.00025).count("mdeg") == 0.25
    assert Angle(-1.5, "mdeg").count("mdeg") == -1.5
    assert Angle(1.5, "deg").rounded("deg") == Angle(2, "deg")


def test_signed_turns() -> None:
    schema = USE.schema
    with closing(Map.of_rows(schema, BENDS)) as on:
        assert not on.findings
        found = {}
        for i in core.things(schema.kinds.index(Chute)):
            core.begin(i, -1)
            line = Chute(i)
            if line.id in {"flat", "hidden"}:
                with pytest.raises(NoVerdict):
                    turns(line)
                with pytest.raises(NoVerdict):
                    turns(line_through(line.places()))
                continue
            corners = turns(line)
            found[line.id] = [a.count("deg") for _, a in corners]
            if line.id == "swing":
                assert [(core.place_lon_ndeg(p._n), core.place_lat_ndeg(p._n)) for p, _ in corners] == [
                    (0, 0),
                    (0, 10000),
                ]
        assert found["one"] == []
        assert found["straight"] == [0]
        assert found["left"] == [-90]
        assert found["right"] == [90]
        assert found["swing"] == [-90, 90]
        assert found["back"] == found["tail"] == [180]
        assert found["pole"] == [90]
        assert found["tiny"] == [-90]
        assert -90.3 < found["over"][0] < -90.2


def test_keep_the_full_turn_until_comparison() -> None:
    report = judge(USE, BENDS, record_passes=True)
    assert not report["stopped"]
    assert [(g["key"], g["reason"]) for g in report["gaps"]] == [
        ("chute.bend/flat", "too_short"),
        ("chute.bend/hidden", "too_short"),
    ]
    back, over, tail = report["findings"]
    assert (tail["key"], tail["measured"]) == ("chute.bend/tail", 180)
    assert back["measured"] == 180
    assert over["key"] == "chute.bend/over"
    assert over["unit"] == "deg" and 90.2 < over["measured"] < 90.3
    assert not (over["measured"] * 1000).is_integer()
    rule = copy(USE.rule("chute.bend"))
    rule.settings = rule.settings.split("[comparison]")[0]
    with closing(Map.of_rows(USE.schema, BENDS)), closing(Judge(USE.schema, rule)) as rounded:
        passed = rounded.all(record_passes=True).passed
        assert passed and over["key"] in passed


def test_millidegree_limit_and_profile() -> None:
    rule = copy(USE.rule("chute.bend"))
    rule.rule = copy(rule.rule)
    rule.rule.limit = AtMost("max_bend_mdeg", Angle)
    rule.settings = 'severity="warning"\nwhy="Fine limit"\nmax_bend_mdeg=90287\nrange=[0,180000]'
    with closing(Map.of_rows(USE.schema, BENDS)), closing(Judge(USE.schema, rule)) as fine:
        fine.remember()
        over = next(f for f in fine.all().findings if f["key"] == "chute.bend/over")
        assert (over["measured"], over["unit"]) == (90288, "mdeg")
        fine.lay(profile='["chute.bend"]\nversion=1\nwhy="Allow equality"\nmax_bend_mdeg=90288')
        passed = fine.all(record_passes=True).passed
        assert passed and over["key"] in passed
    rule.rule.limit = AtMost("max_bend_mm", Angle)
    rule.settings = rule.settings.replace("_mdeg", "_mm")
    with pytest.raises(SchemaError, match="unit"):
        rule.said(USE.schema)


if __name__ == "__main__":
    print(json.dumps(judge(USE, BENDS, record_passes=True)))
