"""Answers from the invented park. Also the interpreted oracle for tests/results.mjs."""

import json
import math
import sys
from contextlib import closing
from copy import copy
from pathlib import Path
from random import Random
from typing import Any
from urllib.parse import unquote

import pytest
from loxodrome.rules import Measured, NoVerdict, SchemaError, core, emit, logarithm, meters, mm, near, square_root
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map, Outcome

from example.judge import judge
from tests.park.kinds import Frame, Post

PARK = Path("tests/park")
USE = Use(PARK)
USE.rules = [USE.rule(name) for name in ("post.near", "post.room", "chute.grade")]
ROWS = json.loads((PARK / "results.json").read_text())
PROFILE = (PARK / "room.toml").read_text()


def report(profile: str = "") -> dict[str, Any]:
    return judge(USE, ROWS, profile)


def test_absent_starting_tables_include_each_concrete_kind_and_trial_rules() -> None:
    use = Use(PARK)
    use.rules = [use.rule(name) for name in ("chute.steep", "post.near", "chute.grade")]
    profile = '["chute.grade"]\nversion=1\ntrial=true\nwhy="under review"'
    data = {"crs": "OGC:CRS84", "net": [], "slide": [{"id": "S", "geometry": [[0, 0], [1000, 0]], "posts": ["P"]}]}
    said = judge(use, data, profile, record_passes=True)
    assert said["missing_tables"] == {"chute": ["chute.grade", "chute.steep"]}
    assert said["passed"] == said["tried"]["passed"] == said["tried"]["gaps"] == []
    [gap] = said["gaps"]
    assert (gap["reason"], gap["about"]) == ("missing_table", "post")
    del data["net"]
    assert judge(use, data, profile)["missing_tables"]["net"] == ["post.near"]
    assert "missing_tables" not in judge(use, {"crs": "wrong"})


@pytest.mark.parametrize("kind", ["slide", "net"])
@pytest.mark.parametrize("present", [False, True])
def test_link_unit_names_the_declared_table_even_when_absent(kind: str, present: bool) -> None:
    data: dict[str, Any] = {"crs": "OGC:CRS84", "units": {kind: {"posts": "kg"}}}
    if present:
        data[kind] = []
    with pytest.raises(SchemaError, match=rf"{kind}\.posts has no unit"):
        Map.of_rows(USE.schema, data)


def test_rejected_subjects_have_no_public_positions() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": "A", "geometry": [0, 0]}, {"id": "B", "geometry": [30000, 0]}],
        "slide": [{"id": "S", "geometry": [[0, 0], [1000, 0]], "posts": ["S"]}],
    }
    with closing(Map.of_rows(USE.schema, rows)) as on:
        [wrong] = on.findings
        assert wrong["rule"] == "schema.wrong_link_kind"
        ids = {core.id_of(i): i for i in range(3)}
        assert core.place_on(ids["A"], 1) == -1
        assert core.place_lon_ndeg(core.place_on(ids["B"], 0)) == 30000
        assert core.position_count(ids["S"]) == 0
        assert core.place_on(ids["S"], 0) == -1


def test_bad_declarations_raise_value_errors() -> None:
    with pytest.raises(ValueError, match="JSON object"):
        core.fill_settings(USE.schema.layout, "[]", "")
    with pytest.raises(ValueError, match="Rebuild"):
        core.rule_section(b"\0asm\x01\0\0\0\0\x06\x04rule?")


def test_explain_refuses_repeated_settings() -> None:
    files = r'{"profile":{"text":"bad","te\u0078t":""}}'
    with pytest.raises(ValueError, match="text.*once"):
        core.explain(USE.schema.layout, '{"crs":"OGC:CRS84"}', "post.room/P", [], files, 1)


@pytest.mark.parametrize(
    "settings", ['[{"post.room":"bad","post.room":""},{},false]', '[{},{"post.room":0,"post.room":1},false]']
)
def test_pieces_refuse_repeated_settings(settings: str) -> None:
    with pytest.raises(ValueError, match="post.room.*once"):
        core.Pieces(USE.schema.layout, [], "", settings)


def test_live_table_presence_changes_without_any_subjects() -> None:
    rule = USE.rule("chute.grade")
    crs = {"crs": "OGC:CRS84"}
    with closing(Map.of_rows(USE.schema, crs)) as on, closing(Judge(USE.schema, rule)) as single:
        live = Live(on, [rule])
        try:
            edits: list[dict[str, Any]] = [{}, {"chute": []}, {"chute": None}]
            for edit, missing in zip(edits, (True, False, True), strict=True):
                live.change({**crs, **edit})
                expected = {"chute": ["chute.grade"]} if missing else {}
                if missing:
                    with pytest.raises(ValueError, match=r"chute.grade.*chute.*\[\]"):
                        core.rule_texts(single.number)
                else:
                    core.rule_texts(single.number)
                assert live.outcome().missing_tables == single.all().missing_tables == expected
        finally:
            for one in live.judges:
                one.close()


def test_a_selection_names_absent_starting_tables() -> None:
    use, crs = Use(PARK), {"crs": "OGC:CRS84"}
    absent = {"post": ["post.clear"]}
    with closing(Judge(use.schema, use.rule("post.clear"))) as judge:
        with closing(Map.of_rows(use.schema, {**crs, "net": [], "slide": []})) as on:
            for recording in ({}, {"record_passes": True, "record_skips": True}):
                whole = judge.all(**recording)
                judge.some([], **recording)
                assert vars(judge.said()[0]) == vars(whole)
                assert whole.missing_tables == absent
            assert judge.again(0)[0].missing_tables == absent
            judge.some([12345])  # Nothing that this rule can judge.
            assert judge.said()[0].missing_tables == absent
            judge.lay(profile='["post.clear"]\nversion=5\ntrial=true\nwhy="under review"')
            assert judge.again(0)[0].missing_tables == absent

            # Each selection keeps what held on the map that it judged.
            judge.some([])
            on.change({**crs, "post": []})
            judge.some([])
            assert judge.said()[0].missing_tables == absent
            judge.some([])
            assert vars(judge.said()[0]) == vars(judge.all())
            assert judge.again(0)[0].missing_tables == judge.all().missing_tables == {}
            judge.some([])
            on.change({**crs, "post": None})
            assert judge.said()[0].missing_tables == {}
            assert judge.again(0)[0].missing_tables == absent
            judge.some([])
        # The map is closed, and the answer still says what it lacked.
        assert judge.said()[0].missing_tables == absent


def test_a_selection_refuses_a_map_with_another_schema() -> None:
    crs: dict[str, Any] = {"crs": "OGC:CRS84"}
    playground = Use(Path("example/playground"))
    with closing(Judge(playground.schema, playground.rule("swing.room"))) as judge:
        with closing(Map.of_rows(playground.schema, crs)):
            judge.some([])
        for tables in ({}, {"corner": []}, {"corner": [{"id": "C", "geometry": [0, 0]}]}):
            with closing(Map.of_rows(USE.schema, {**crs, **tables})):
                for select in (lambda: judge.some([]), lambda: judge.some([0])):
                    with pytest.raises(SchemaError, match="swing.room: the open map has another schema"):
                        select()
        # A refused selection leaves the pending answer alone.
        assert judge.said()[0].missing_tables == {"swing": ["swing.room"]}
        with closing(Map.of_rows(USE.schema, crs)):
            for run in (judge.all, lambda: judge.again(0)):
                with pytest.raises(SchemaError, match="swing.room: the open map has another schema"):
                    run()


def test_a_stopped_selection_keeps_the_notice_of_an_earlier_one(monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(frame: object) -> None:
        raise RuntimeError("interrupted")

    use, crs = Use(PARK), {"crs": "OGC:CRS84"}
    slide = {"id": "S", "geometry": [[0, 0], [1000, 0]], "posts": []}
    with (
        closing(Map.of_rows(use.schema, {**crs, "slide": [slide]})) as on,
        closing(Judge(use.schema, use.rule("frame.posts"))) as judge,
    ):
        judge.some([])
        with monkeypatch.context() as patch:
            patch.setattr(judge.rule, "judge", stop)
            with pytest.raises(SchemaError, match="interrupted"):
                judge.some(core.subjects(judge.judges))
        assert judge.said()[0].missing_tables == {"net": ["frame.posts"]}
        assert judge.said()[0].missing_tables == {}  # Collected once.

        with monkeypatch.context() as patch:
            patch.setattr(judge.rule, "judge", stop)
            with pytest.raises(SchemaError, match="interrupted"):
                judge.some(core.subjects(judge.judges))
        on.change({**crs, "net": []})
        # Unlike some(), again() starts anew.
        assert judge.again(core.subjects(judge.judges)[0])[0].missing_tables == {}


def test_selections_of_several_rules_name_each_absent_table() -> None:
    use, both = Use(PARK), Outcome()
    with closing(Map.of_rows(use.schema, {"crs": "OGC:CRS84", "net": []})):
        for name in ("post.near", "post.room", "post.clear"):
            with closing(Judge(use.schema, use.rule(name))) as judge:
                judge.some([])
                both.add(judge.said()[0])
    assert both.missing_tables == {"slide": ["post.near"], "post": ["post.clear", "post.room"]}


def test_live_answers_leave_absent_tables_to_the_outcome() -> None:
    crs: dict[str, Any] = {"crs": "OGC:CRS84"}
    rows = {**crs, "post": [], "slide": [{"id": "S", "geometry": [[0, 0], [1000, 0]], "posts": []}]}
    with closing(Map.of_rows(USE.schema, rows)) as on:
        live = Live(on, [USE.rule("post.near")])
        try:
            assert live.said and live.outcome().missing_tables == {"net": ["post.near"]}
            # S is not judged again, so its answer may not keep the old notice.
            live.change({**crs, "net": []})
            assert live.said and live.outcome().missing_tables == {}
        finally:
            for one in live.judges:
                one.close()


def key_map() -> dict[str, Any]:
    """Separate groups of three. Each has one ordinary link and one emitted target."""
    rng = Random(489)
    ids = ["/", "@", "%", "%40", "a/b", "a%2Fb", "a@b", "a%40b"]
    while len(ids) < 192:
        name = "".join(rng.choices("AB/%@#25F40", k=rng.randrange(1, 24)))
        if name not in ids:
            ids.append(name)
    rng.shuffle(ids)
    rows: dict[str, Any] = {"crs": "OGC:CRS84", "net": [], "post": [], "slide": []}
    for i in range(0, len(ids), 3):
        x = i * 100000
        post, slide, support = ids[i : i + 3]
        rows["post"].extend([{"id": post, "geometry": [x, 0]}, {"id": support, "geometry": [x + 90000, 0]}])
        rows["slide"].append({"id": slide, "geometry": [[x - 10000, 4500], [x + 10000, 4500]], "posts": [support]})
    # A missing link end can have an empty id, even though a valid row cannot.
    rows["slide"].append({"id": "lost", "geometry": [[-90000, 0], [-80000, 0]], "posts": [""]})
    return rows


def test_read_every_key_back() -> None:
    rows = key_map()
    out = judge(USE, rows)
    assert len(out["findings"]) == 129 and len(out["gaps"]) == 1
    for answer in out["findings"] + out["gaps"]:
        left, marker, right = answer["key"].partition("@")
        rule, *judged = map(unquote, left.split("/"))
        targets = list(map(unquote, right.split("/"))) if marker else []
        if rule.startswith("schema."):
            assert judged == answer["subjects"] and targets == [answer["property"]]
            continue
        split = 1 if answer["rule"] == "post.room" else 2
        subjects = answer["subjects"]
        assert (rule, judged, targets) == (answer["rule"], subjects[:split], subjects[split:])


def test_single_finding_names_both_subjects() -> None:
    use = copy(USE)
    use.rules = [use.rule("post.near")]
    said = judge(use, json.loads((PARK / "single.json").read_text()))
    [finding] = said["findings"]
    assert (finding["key"], finding["subjects"]) == ("post.near/S/P", ["S", "P"])
    assert finding["limit"]["certain"] and not finding["limit"]["alternatives"]
    assert not (said["gaps"] or said["problems"] or said["stopped"])


def test_both_ends_survive_the_same_uncertainty() -> None:
    gaps = [gap for gap in report()["gaps"] if gap["rule"] == "post.near"]
    assert all("subject" not in g for g in gaps)
    assert [(g["key"], g["subjects"], g["reason"]) for g in gaps] == [
        ("post.near/L/R", ["L", "R"], "missing_value"),
        ("post.near/L/T", ["L", "T"], "missing_value"),
    ]
    assert all("subject" not in g for g in gaps)


def test_a_permit_and_a_rejected_drawing_have_different_null_pins() -> None:
    park = Use(PARK)
    rows = {
        "crs": "OGC:CRS84",
        "permit": [{"id": "P", "signed": False}],
        "slide": [{"id": "S", "posts": ["A", "A", "A"]}],
        "net": [],
        "post": [{"id": "A", "geometry": [0, 0]}],
    }
    with closing(Map.of_rows(park.schema, rows)) as on:
        live = Live(on, [park.rule("permit.signed"), park.rule("frame.posts")])
        unsigned, broken = live.outcome().findings
        assert unsigned["at"] is broken["at"] is None
        assert unsigned["no_place"] is True and "no_place" not in broken
        [gap] = live.outcome().gaps
        assert gap["key"] == "frame.posts/S" and gap["cause"] == broken["key"]
        live.change({"crs": "OGC:CRS84", "permit": [{"id": "P", "signed": True}]})
        assert live.outcome().findings == [broken]


def test_one_call_can_give_two_findings_and_replace_them_on_edit() -> None:
    live = Live(Map.of_rows(USE.schema, ROWS), [USE.rule("post.room")])
    a, b, broken = live.outcome().findings
    assert broken["rule"] == "schema.geometry"
    assert [a["key"], b["key"]] == ["post.room/P@A", "post.room/P@B"]
    assert [a["subjects"], b["subjects"]] == [["P", "A"], ["P", "B"]]
    assert a["measured"] < b["measured"] and a["at"] != b["at"]
    assert a["shown"] == b["shown"] == {"post": {"lat_ndeg": 0, "lon_ndeg": 0}}
    moved = {**ROWS["slide"][0], "geometry": [[-10000, 25000], [10000, 25000]]}
    live.change({"crs": "OGC:CRS84", "slide": [moved]})
    assert live.outcome().findings == [b, broken]
    live.change({"crs": "OGC:CRS84", "slide": ROWS["slide"][::-1]})
    assert live.outcome().findings == [a, b, broken]
    live.on.close()


def test_only_the_local_calculation_is_lost() -> None:
    said = report()
    assert not said["stopped"]
    assert [(g["subjects"], g["reason"]) for g in said["gaps"] if g["rule"] == "chute.grade"] == [
        (["upright"], "schema"),
        (["wet"], "cannot_measure"),
    ]
    assert [f["key"] for f in said["findings"] if f["rule"] == "chute.grade"] == ["chute.grade/steep"]


def test_profile_changes_comparison_and_keeps_measurements() -> None:
    def room(profile: str) -> list[dict[str, Any]]:
        return [f for f in report(profile)["findings"] if f["rule"] == "post.room"]

    normal, busy = room(""), room(PROFILE)
    assert len(normal) == 2 and len(busy) == 3
    assert busy[2]["key"] == "post.room/P@C"
    assert [f["limit"]["value"] for f in busy] == [1800] * 3
    assert [dict(f, limit=None) for f in busy[:2]] == [dict(f, limit=None) for f in normal]


@pytest.mark.parametrize(
    "problem",
    [
        "domain",
        "log",
        "divide",
        "bare_root",
        "declined",
        "broken",
        "fake_domain",
        "fake_zero",
        "twice",
        "mixed",
        "wrong_type",
    ],
)
def test_a_partial_answer_never_survives(problem: str) -> None:
    def partial(post: Post) -> Measured:
        first, second = near(Frame, post, meters(2.1))
        emit(first, Measured(mm(1)))
        emit(second, Measured(mm(2000)))
        if problem == "domain":
            return Measured(mm(square_root(-1, post)))
        if problem == "log":
            return Measured(mm(logarithm(-0.0, post)))
        if problem == "divide":
            divisor = 0.0
            return Measured(mm(1.0 / divisor))
        if problem == "bare_root":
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
            emit(first, Measured(mm(2)))
        if problem == "wrong_type":
            emit(post, Measured(2))
        return Measured(mm(2))

    rule = copy(USE.rule("post.room"))
    rule.judge = partial
    # Keep one judged post. Both frames must still be readable by the search
    # so the test reaches the failure after the second emission.
    slides = [{**row, "posts": ["P"]} for row in ROWS["slide"][:2]]
    on = Map.of_rows(USE.schema, {"crs": "OGC:CRS84", "net": [], "post": ROWS["post"][:1], "slide": slides})
    assert not on.findings
    one = Judge(USE.schema, rule)
    if problem in {"domain", "log", "divide", "declined"}:
        out = one.all(record_passes=True)
        assert out.passed == []
        assert not out.findings
        assert [(g["key"], g["reason"], g["about"]) for g in out.gaps] == [
            ("post.room/P", "cannot_measure" if problem == "declined" else "arithmetic", "P")
        ]
    else:
        with pytest.raises(SchemaError):
            one.all(record_passes=True)
        assert not one.said()[0].findings
    one.close()
    on.close()


if __name__ == "__main__":
    print(json.dumps(key_map() if "--keys" in sys.argv else report(PROFILE if len(sys.argv) > 1 else "")))
