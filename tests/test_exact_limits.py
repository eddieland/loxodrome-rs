"""Check the same park readings when settings, exceptions and profiles change."""

import json
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import AtMost, Band, Example, Length, Measured, SchemaError, also, draw, fails, mm
from loxodrome.rules.check import check
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from tests.park.kinds import Chute

PARK = Use(Path("tests/park"))
SCHEMA = PARK.schema
PROFILE = '["chute.run"]\nversion=1\nwhy="shorter step"\n'


def test_mixed_readings_and_exceptions_follow_their_own_edges() -> None:
    ride = copy(PARK.rule("chute.run"))
    ride.rule = copy(ride.rule)
    ride.rule.limit = AtMost("max_start_mm", Length, exact=False)
    ride.settings = ride.settings.split("[comparison]")[0] + '\n[comparison]\nmax_end_mm="exact"\n'

    # Whole survey heights. The rule computes a fraction of a millimetre.
    def read(chute: Chute) -> Measured:
        also("max_end_mm", chute.geometry.height_at(chute.end()) * 0.1)
        return Measured(chute.geometry.height_at(chute.start()) * 0.1)

    ride.judge = read
    rows = {
        "crs": "OGC:CRS84",
        "chute": [
            dict(id=name, geometry=[[0, 0, 20003], [20000, 0, end]], **flags)
            for name, end, flags in [
                ("ordinary", 3003, dict(staffed=False, has_rail=False)),
                ("help", 4503, dict(staffed=True)),
                ("unknown", 3003, {}),
                ("level", 3000, dict(staffed=False, has_rail=False)),
            ]
        ],
    }
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, ride)) as judge:
        judge.remember()
        first = judge.all(record_passes=True).sorted()
        assert [(f["key"], f["measured"], f["limit"]["value"]) for f in first.findings] == [
            ("chute.run/help", 450.3, 450),
            ("chute.run/ordinary", 300.3, 300),
        ]
        assert all(f["limit"]["comparison"] == "exact" and f["limit"]["name"] == "max_end_mm" for f in first.findings)
        assert first.findings[0]["limit"]["where"] == {"staffed": "true"}
        assert [g["key"] for g in first.gaps] == ["chute.run/unknown"]
        assert first.passed == ["chute.run/level"]
        assert [(r["measured"], r["comparison"]) for r in first.pass_readings[0]["readings"]] == [
            (2000, "rounded"),
            (300, "exact"),
        ]
        judge.lay(profile=PROFILE + "max_end_mm=301")
        changed = judge.all(record_passes=True).sorted()
        assert changed.passed == ["chute.run/level", "chute.run/ordinary", "chute.run/unknown"]
        assert changed.pass_readings[1]["readings"][1]["measured"] == 300.3
        assert changed.pass_readings[1]["readings"][1]["limits"] == [{"value": 301}]
        assert not judge.all().pass_readings
        with pytest.raises(SchemaError, match="comparison"):
            judge.lay(profile=PROFILE + 'comparison = {max_end_mm="rounded"}')
        assert judge.all().findings == changed.findings


def test_links_and_emissions_reuse_the_unrounded_reading() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "slide": [
            dict(id=name, geometry=[[0, -1000], [0, 1000]], posts=posts, age_group="all")
            for name, posts in [("S", ["P", "Q", "P"]), ("T", ["R"])]
        ],
        "post": [
            dict(id=name, geometry=[x, 0], age_group="all") for name, x in [("P", 13472), ("Q", 13477), ("R", 50000)]
        ],
        "net": [],
    }
    with closing(Map.of_rows(SCHEMA, rows)):
        for id_, suffix, value in [("post.near", "S/Q", 1500.253), ("post.room", "P@T", 1499.696)]:
            rule = PARK.rule(id_)
            name = rule.rule.limit.name
            settings = rule.settings.split("[comparison]")[0].replace("= 500", "= 1500")
            with closing(Judge(SCHEMA, rule)) as judge:
                judge.remember()
                key = f"{id_}/{suffix}"
                for comparison in ["rounded", "exact", "rounded"]:
                    judge.lay(file=settings + f'\n[comparison]\n{name}="{comparison}"')
                    said = judge.all(record_passes=True)
                    if comparison == "rounded":
                        assert said.passed and key in said.passed and not said.pass_readings
                    else:
                        [fault] = [f for f in said.findings if f["key"] == key]
                        assert fault["measured"] == value and fault["unit"] == "mm"
                        assert fault["limit"]["comparison"] == "exact"
                        assert [r["key"] for r in said.pass_readings] == said.passed
                        if id_ == "post.near":
                            assert said.passed == ["post.near/S/P"] * 2


def test_both_band_edges_and_fractional_expectations() -> None:
    rule = copy(PARK.rule("chute.band"))
    rule.rule = copy(rule.rule)
    rule.rule.limit = Band("level_mm", "room_mm", Length, exact=True)
    rule.settings = rule.settings.split("[comparison]")[0]

    def clearance(chute: Chute) -> Measured:
        return Measured(chute.geometry.height_at(chute.start()) * 0.1)

    rule.judge = clearance
    rule.examples = []
    for h in (9997, 10000, 10003, 29997, 30000, 30003):
        chute = draw(Chute, "C", geometry=[(0, 0, mm(h)), (2, 0, mm(h))], staffed=False)
        expect = [fails("C", mm(h / 10), at=(0, 0))] if 10000 < h < 30000 else []
        rule.examples.append(Example(str(h), [chute], *expect))
    assert not check(SCHEMA, rule)
    rule.examples[2].expect[0].value = mm(1000)
    assert "1000.3 mm measured, 1000 expected" in check(SCHEMA, rule)[0]
    for name in ["level_mm", "room_mm", "typo"]:
        rule.settings = rule.settings.split("[comparison]")[0] + f'\n[comparison]\n{name}="rounded"'
        with pytest.raises(SchemaError, match=name):
            rule.said(SCHEMA)


def test_never_ignore_a_bad_choice() -> None:
    ride = copy(PARK.rule("chute.run"))
    base = ride.settings.split("[comparison]")[0]
    for setting in ['min_run_mm="exact"', 'max_end_mm="exactly"', "max_end_mm=true"]:
        ride.settings = base + "\n[comparison]\n" + setting
        with pytest.raises(SchemaError):
            ride.said(SCHEMA)
    ride.settings = base
    ride.rule = copy(ride.rule)
    ride.rule.limit = AtMost("max_start_mm", Length, exact=True)
    assert json.loads(ride.said(SCHEMA))["rule"]["limit"]["exact"]
    with closing(Judge(SCHEMA, ride)) as judge, pytest.raises(SchemaError, match="disagrees"):
        judge.lay(file=base + '\n[comparison]\nmax_start_mm="rounded"')
