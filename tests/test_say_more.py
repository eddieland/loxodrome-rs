"""The same five park rules before repairs, on a live map and after a fresh load."""

import json
from contextlib import closing
from copy import copy, deepcopy
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import Measured, Place, SchemaError, core, emit, meters, mm, near
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map

from example.judge import judge
from tests.park.kinds import Chute, Frame, crossings

PARK = Path("tests/park")
NAMES = ["chute.crossings", "chute.surveys", "post.depth", "frame.posts", "post.pair"]
USE = Use(PARK)
USE.rules = [USE.rule(name) for name in NAMES]
ROWS = json.loads((PARK / "say-more.json").read_text())
REVIEW = '["post.depth"]\nversion=1\nmax_levels=3\nwhy="one more level"\n["chute.crossings"]\nversion=1\nmin_clearance_mm=1400\nwhy="narrow"'
STEM = "chute.surveys/R%23@S%23%25%2F%40#"


PREFIX = "ride#/@%"
EXCEPTION = '["chute.crossings"]\nversion=1\nwhy="extra room"\nexcept=[{where={corner=false},min_clearance_mm=1600}]'


def prefixed() -> dict[str, Any]:
    # B meets C twice at exactly the ordinary limit. A lacks a survey.
    return {
        "crs": "OGC:CRS84",
        "net": [],
        "slide": [],
        "post": [],
        "corner": [],
        "chute": [
            dict(id=PREFIX + "C", geometry=[[0, 0, 2000], [40000, 0, 2000]], is_wet=True, corner=None),
            dict(
                id=PREFIX + "B",
                geometry=[[10000, -10000, 500], [10000, 10000, 500], [30000, 10000, 500], [30000, -10000, 500]],
                is_wet=False,
                corner=None,
            ),
            dict(id=PREFIX + "A", geometry=[[20000, -10000, None], [20000, 10000, None]], is_wet=False, corner=None),
        ],
    }


def test_two_crossings_and_one_gap_under_an_exception_for_none() -> None:
    rows = prefixed()
    out = judge(USE, rows, EXCEPTION)
    assert not out["stopped"]
    stem = "chute.crossings/ride%23%2F%40%25C@ride%23%2F%40%25"
    assert [f["key"] for f in out["findings"]] == [stem + "B#0:10000:0", stem + "B#0:30000:0"]
    for f in out["findings"]:
        assert f["limit"]["where"] == {"corner": None}
        assert f["limit"]["value"] == 1600
    [gap] = out["gaps"]
    assert (gap["key"], gap["about"], gap["reason"]) == (stem + "A#0:20000:0", PREFIX + "A", "missing_height")
    clear = judge(USE, rows, record_passes=True)
    assert not clear["findings"]
    assert clear["passed"] == [stem + "B#0:10000:0", stem + "B#0:30000:0"]
    del rows["chute"][0]["corner"]
    unknown = judge(USE, rows, EXCEPTION)
    assert not unknown["findings"]
    assert unknown["gaps"][0] == gap
    assert [(g["key"], g["reason"], g["about"]) for g in unknown["gaps"][1:]] == [
        (f["key"], "missing_link", "corner") for f in out["findings"]
    ]


def snapshots() -> list[dict[str, Any]]:
    before = deepcopy(ROWS)
    reordered = deepcopy(before)
    reordered["chute"].reverse()
    reordered["post"].reverse()
    reordered["slide"].insert(
        0, {"id": "E", "geometry": [[105000, -10000], [105000, 10000]], "posts": ["Q"], "corner": None}
    )
    after = deepcopy(reordered)
    after["chute"][0]["geometry"] = [[100000, 0, 0], [120000, 0, 0], [140000, 0, None]]
    after["chute"][2]["geometry"] = [[10000, -10000, 501], [10000, 10000, 501]]
    after["corner"][1]["part_of"] = None
    after["slide"][1]["posts"] = ["P", "Q"]
    after["post"][1]["geometry"] = [2100000, 0]
    loop = deepcopy(after)
    loop["corner"][1]["part_of"] = "inner"
    return [before, reordered, after, loop]


def damaged_survey() -> dict[str, Any]:
    rows = snapshots()[1]
    for chute in rows["chute"]:
        if chute["id"] == "A":
            for vertex in chute["geometry"]:
                vertex[2] = 501
        if chute["id"] in ("B", "R#"):
            chute["geometry"][0][2] = "bad"
    return rows


def test_schema_gaps_belong_to_one_emission_and_probes_do_not_consume_them() -> None:
    out = judge(USE, damaged_survey())
    assert not out["stopped"]
    [gap] = out["gaps"]
    assert gap["key"] == "chute.crossings/C@B#0:20000:0"
    assert gap["cause"] == "schema.height/B@geometry"
    keys = {f["key"] for f in out["findings"]}
    assert {"chute.crossings/C@A#0:10000:0", "schema.height/R%23@geometry", STEM + "1:130000:0"} <= keys


def test_repairs() -> None:
    before, reordered, after, loop = snapshots()
    expected = [judge(USE, rows) for rows in (before, reordered, after, loop)]
    assert all(not out["stopped"] for out in expected)
    findings = [{f["key"]: f for f in out["findings"]} for out in expected]
    first, extra, fixed, cycle = findings
    assert set(first) == {
        "chute.crossings/C@B#0:20000:0",
        STEM + "0:110000:0",
        STEM + "1:130000:0",
        "post.depth/P",
        "frame.posts/S%23%25%2F%40",
        "post.pair/P@Q",
    }
    assert first["post.depth/P"]["bound"] == "lower"
    assert first["post.depth/P"]["measured"] == 3
    assert first["frame.posts/S%23%25%2F%40"]["measured"] == 3
    assert first["chute.crossings/C@B#0:20000:0"]["measured"] == 1499
    assert [(g["key"], g["reason"], g["about"]) for g in expected[0]["gaps"]] == [
        ("chute.crossings/C@A#0:10000:0", "missing_height", "A")
    ]
    assert first.items() <= extra.items()
    assert len(extra) == len(first) + 1
    assert set(fixed) == {"chute.crossings/C@A#0:10000:0", "chute.crossings/C@B#0:20000:0", STEM + "1:130000:0"}
    assert fixed[STEM + "1:130000:0"] == first[STEM + "1:130000:0"]
    assert [(g["key"], g["reason"], g["about"]) for g in expected[2]["gaps"]] == [("post.depth/P", "missing_link", "U")]
    assert all(cycle["post.depth/" + end]["measured"] == 4 for end in "PQ")
    capped = judge(USE, loop, REVIEW.replace("max_levels=3", "max_levels=4"))
    assert [(g["key"], g["reason"]) for g in capped["gaps"]] == [("post.depth/" + end, "horizon") for end in "PQ"]
    with closing(Map.of_rows(USE.schema, before)) as on:
        live = Live(on, USE.rules)
        for rows, fresh in zip((reordered, after, loop, before), (*expected[1:], expected[0])):
            edit = {**rows, "removed": ["E"]} if rows is before else rows
            live.change(edit)
            assert live.outcome().findings == fresh["findings"]
            assert live.outcome().gaps == fresh["gaps"]
        for rule in live.judges:
            rule.close()


def test_the_written_list_survives_an_absent_post() -> None:
    sheet = {"id": "S", "geometry": [[0, 0], [1000, 0]], "posts": ["P", "Q", "P"]}
    rows = {"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [0, 0]}], "slide": [sheet], "net": []}
    count = USE.rule("frame.posts")
    with closing(Map.of_rows(USE.schema, rows)) as on, closing(Judge(USE.schema, count)) as rule:

        def resolved(frame: Frame) -> Measured:
            return Measured(len(frame.posts))

        follow = copy(count)
        follow.judge = resolved
        with closing(Judge(USE.schema, follow)) as other:
            gap = other.all().gaps[0]
            assert gap["reason"] == "schema"
            assert gap["cause"] == "schema.missing_target/S@posts"

        rule.remember()
        for _ in range(2):
            result = rule.all()
            assert not result.gaps
            assert [(f["key"], f["measured"]) for f in result.findings] == [("frame.posts/S", 3)]
        on.change({"crs": "OGC:CRS84", "post": [{"id": "Q", "geometry": [1000000, 0]}]})
        assert rule.all().findings == result.findings
        on.change({"crs": "OGC:CRS84", "removed": ["Q"]})
        assert rule.all().findings == result.findings
        on.change({"crs": "OGC:CRS84", "slide": [{**sheet, "posts": ["P", "Q"]}]})
        result = rule.all()
        assert not result.findings and not result.gaps


def test_a_window_does_not_transfer_the_pair() -> None:
    with closing(Map.of_rows(USE.schema, ROWS)), closing(Judge(USE.schema, USE.rule("post.pair"))) as rule:
        posts = {core.id_of(post): post for post in core.subjects(rule.judges)}
        rule.remember()
        expected = rule.all(record_passes=True)
        assert expected.passed == [] and not expected.gaps
        rule.some(iter([posts["Q"]]))
        window, _ = rule.said()
        assert not window.findings
        assert window.gaps == [
            dict(
                rule="post.pair",
                key="post.pair/P@Q",
                subjects=["P", "Q"],
                code="G015",
                reason="owner_not_selected",
                about="P",
            )
        ]
        assert rule.again(posts["Q"])[0].gaps == window.gaps
        rule.some([posts["Q"], posts["P"]])
        assert vars(rule.said()[0]) == vars(rule.all())
        assert [f["key"] for f in rule.again(posts["P"])[0].findings] == ["post.pair/P@Q"]


def test_selected_end_can_own_another_pair_and_keep_the_gap() -> None:
    rows = deepcopy(ROWS)
    rows["post"].append(dict(id="A/@#", geometry=[1992000, 0]))
    with closing(Map.of_rows(USE.schema, rows)), closing(Judge(USE.schema, USE.rule("post.pair"))) as rule:
        posts = {core.id_of(post): post for post in core.subjects(rule.judges)}
        rule.remember()
        core.judge_passes(rule.number, 1)
        rule.some([posts["P"]])
        out, _ = rule.said()
        assert out.passed == []
        assert [f["key"] for f in out.findings] == ["post.pair/P@Q"]
        assert [(g["key"], g["reason"], g["about"]) for g in out.gaps] == [
            ("post.pair/A%2F%40%23@P", "owner_not_selected", "A/@#")
        ]
        whole = rule.all(record_passes=True)
        assert not whole.gaps
        assert whole.passed == ["post.pair/A%2F%40%23@Q"]
        assert [f["key"] for f in whole.findings] == ["post.pair/A%2F%40%23@P", "post.pair/P@Q"]


def test_upper_bound_and_edge() -> None:
    original = USE.rule("chute.crossings")
    limited = copy(original)

    def upper(chute: Chute) -> Measured:
        return Measured(mm(1499 if chute.is_wet else 1500)).upper_bound("missing_height", chute)

    limited.judge = upper
    with closing(Map.of_rows(USE.schema, ROWS)), closing(Judge(USE.schema, limited)) as rule:
        rule.remember()
        result = rule.all()
        assert [(f["key"], f["bound"]) for f in result.findings] == [("chute.crossings/C", "upper")]
        assert [(g["reason"], g["about"]) for g in result.gaps] == [("missing_height", id) for id in ("A", "B", "R#")]
        rule.lay(profile=REVIEW)
        assert len(rule.all().gaps) == 4


def test_duplicate_or_unfinished_emission_stops_the_rule() -> None:
    def repeat(chute: Chute) -> Measured:
        for other in near(Chute, chute, meters(1)):
            for at in crossings(chute, other):
                twice(other, at)
        return Measured.nothing()

    def twice(other: Chute, at: Place) -> None:
        emit(other, lambda: Measured(mm(10)).at(at), at)
        emit(other, lambda: Measured(mm(20)).at(at), at)

    def empty(chute: Chute) -> Measured:
        emit(chute, lambda: Measured.nothing())
        return Measured.nothing()

    for function in (repeat, empty):
        loaded = copy(USE.rule("chute.crossings"))
        loaded.judge = function
        with (
            closing(Map.of_rows(USE.schema, ROWS)),
            closing(Judge(USE.schema, loaded)) as rule,
            pytest.raises(SchemaError) as error,
        ):
            rule.all()
        if function is repeat:
            assert f"test_say_more.py:{twice.__code__.co_firstlineno + 2}:" in str(error.value)
            assert 'emit repeated partner "A"' in str(error.value)
            assert "emit(other, lambda: Measured(value), place)" in str(error.value)


def test_horizon_rejects_a_longer_walk() -> None:
    file = (PARK / "rules/post_depth.toml").read_text()
    with closing(Judge(USE.schema, USE.rule("post.depth"))) as rule:
        with pytest.raises(SchemaError, match="horizon"):
            rule.lay(file=file.replace("[1, 4]", "[1, 5]"))
        with pytest.raises(SchemaError, match="horizon"):
            rule.lay(file=file.replace("range = [1, 4]", 'except = [{ where = {age_group="all"}, max_levels=5 }]'))
        with pytest.raises(SchemaError, match="horizon"):
            rule.lay(profile=REVIEW.replace("max_levels=3", "max_levels=5"))
        with pytest.raises(SchemaError, match="horizon"):
            rule.lay(profile=REVIEW.replace("max_levels=3", 'except=[{where={age_group="all"},max_levels=5}]'))
    with closing(Judge(USE.schema, USE.rule("post.pair"))) as pair:
        with pytest.raises(SchemaError, match="horizon"):
            pair.lay(file=(PARK / "rules/post_pair.toml").read_text().replace("1500", "2001"))


if __name__ == "__main__":
    cases: list[dict[str, Any]] = [
        dict(data=rows, profile=profile, expected=judge(USE, rows, profile, record_passes=True))
        for rows in [*snapshots(), damaged_survey()]
        for profile in ("", REVIEW, REVIEW.replace("max_levels=3", "max_levels=4"))
    ]
    for known in (True, False):
        rows = prefixed()
        if not known:
            del rows["chute"][0]["corner"]
        for profile in ("", EXCEPTION):
            cases.append(
                dict(
                    data=rows,
                    profile=profile,
                    expected=judge(USE, rows, profile, record_passes=True),
                    fresh=known and not profile,
                    no_corner=known and bool(profile),
                )
            )
    print(json.dumps(cases))
