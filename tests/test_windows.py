"""A working snapshot can lose or gain a coverage claim even without row edits."""

import json
from contextlib import closing
from copy import copy
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import Measured, SchemaError, core, meters, near_if_covered
from loxodrome.rules.describe import typescript
from loxodrome.rules.load import Use
from loxodrome.rules.run import Covers, Judge, Live, Map

from example.judge import judge
from tests.park.kinds import Chute, Post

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
    assert "kerb: [string, ...string[]];" in types
    assert "covers?:" in types
    assert 'incoming_m?: Partial<Record<"frame.posts" | "walk.left" | "walk.right", number>>' in types
    kinds = next(line for line in types.splitlines() if "kinds?: Partial" in line)
    assert '"net"' in kinds and '"slide"' in kinds and '"frame"' not in kinds


Rows = dict[str, Any]


def timeline(names: list[str], initial: Rows, *edits: Rows) -> Rows:
    """Judge each snapshot afresh, and keep the small edits for the live hosts."""
    use = copy(PARK)
    use.rules = [PARK.rule(name) for name in names]
    rows: Rows = {"crs": CRS}
    steps = []
    for change in (initial, *edits):
        if "covers" in change:
            rows["covers"] = change["covers"]
        for table in sorted((rows.keys() | change.keys()) - {"covers", "removed", "crs"}):
            if table in change and change[table] is None:
                rows.pop(table, None)
                continue
            things = {r["id"]: r for r in rows.get(table, []) if r["id"] not in change.get("removed", [])}
            things.update((r["id"], r) for r in change.get(table, []))
            rows[table] = list(things.values())
        expected = judge(use, rows, record_passes=True)
        assert not expected["stopped"]
        steps.append(dict(edit={"crs": CRS, **change}, data=rows.copy(), expected=expected))
    return dict(names=names, steps=steps)


def ordered() -> Rows:
    a = dict(id="A", geometry=[[0, 0], [1000, 0]], kerb=["K"])
    b = dict(id="B", geometry=[[20000, 0], [21000, 0]], kerb=["K"], beside=[])
    c = dict(b, id="C", pace=9)
    return timeline(
        ["walk.first"],
        dict(
            walk=[dict(a, beside=["C", "B"]), c, dict(b, pace=3)],
            kerb=[dict(id="K", geometry=[[0, 0, None], [1000, 0, None]])],
        ),
        dict(walk=[dict(b, pace=9), dict(c, pace=3)]),
        dict(walk=[dict(a, beside=["B", "C", "B"]), b]),
        dict(walk=[dict(b, pace=5)], removed=["C"]),
        dict(covers=dict(shell=SHELL)),
        dict(walk=[a]),
        dict(walk=[dict(a, beside=[])]),
    )


def test_first_needs_all_targets_but_only_one_pace() -> None:
    passed, failed, pace, absent, window, unknown, empty = replay(ordered())
    assert passed["passed"] == ["walk.first/A"]
    [finding] = failed["findings"]
    assert finding["key"] == "walk.first/A"
    assert finding["measured"] == 9 and finding["at"] == {"lat_ndeg": 0, "lon_ndeg": 0}
    for report, reason in zip(
        (pace, absent, window, unknown), ("missing_value", "schema", "outside_coverage", "missing_link")
    ):
        assert not report["passed"]
        assert [(g["key"], g["reason"]) for g in report["gaps"]] == [("walk.first/A", reason)]
    assert not empty["passed"] and not empty["gaps"]


def sideways() -> Rows:
    line = [[0, 0], [1000, 0]]
    a = dict(id="A", geometry=line, left="L", right="R", kerb=["L", "R"], beside=["D", "B", "A", "B"])
    b = dict(a, id="B", geometry=[[20000, 0], [21000, 0]], left="K", kerb=["K", "R"], beside=[])
    c = dict(a, id="C", geometry=[[30000, 0], [31000, 0]], right="K", kerb=["L", "K"], beside=[])
    d = dict(a, id="D", beside=[])
    kerbs = [dict(id=k, geometry=[[x, y, None] for x, y in line]) for k in "KLR"]
    return timeline(
        ["walk.sideways"],
        dict(walk=[b, a, d, c], kerb=kerbs),
        dict(covers=dict(shell=SHELL)),
        dict(covers=dict(shell=SHELL, incoming_m={"walk.left": 5, "walk.right": 5})),
        dict(kerb=None),
        dict(kerb=kerbs, covers=None, walk=[dict(b, beside=["lost"])]),
        dict(walk=[b, {key: value for key, value in c.items() if key != "beside"}]),
        dict(walk=[c, {key: value for key, value in d.items() if key != "right"}]),
        dict(walk=[d, dict(a, beside=["C"])]),
    )


def test_sideways_needs_the_whole_component() -> None:
    full, edge, inside, table, lost, incomplete, incoming, shorter = replay(sideways())
    assert full == inside
    assert [(f["key"], f["measured"]) for f in full["findings"]] == [("walk.sideways/A", 3)]
    for snapshot, why in [
        (edge, "outside_coverage"),
        (table, "missing_table"),
        (lost, "schema"),
        (incomplete, "missing_link"),
        (incoming, "unknown_incoming"),
    ]:
        assert "walk.sideways/A" not in snapshot["passed"]
        assert [g["reason"] for g in snapshot["gaps"] if g["key"] == "walk.sideways/A"] == [why]
    assert "walk.sideways/A" in shorter["passed"]


def installations() -> Rows:
    frame = dict(id="F", geometry=[[98000, 0], [100000, 0]], posts=["P", "Q"], age_group=None)
    return timeline(
        ["frame.posts", "post.near"],
        dict(post=[dict(id="P", geometry=[98000, 0], age_group=None)], slide=[frame]),
        dict(covers=dict(shell=SHELL)),
        dict(covers=dict(shell=SHELL, kinds={"post": "world"})),
        dict(covers=dict(shell=SHELL), post=[dict(id="Q", geometry=[102000, 0], age_group=None)]),
        dict(removed=["Q"]),
        dict(covers=None),
        dict(post=None),
        dict(covers=dict(shell=SHELL, kinds={"post": "world"})),
        dict(post=[]),
        dict(post=[dict(id="P", geometry=[98000, 0], age_group=None)]),
    )


def kerbs() -> Rows:
    walk = dict(id="W", geometry=[[0, 0], [1000, 0]], pace=100)
    edge = dict(id="K", geometry=[[120000, 0, None], [130000, 0, None]])
    return timeline(
        ["walk.pace"],
        dict(walk=[walk]),
        dict(walk=[dict(walk, kerb=[])]),
        dict(walk=[dict(walk, kerb=["K"])]),
        dict(kerb=[]),
        dict(covers=dict(shell=SHELL)),
        dict(kerb=[edge]),
        dict(walk=[dict(walk, pace=101, kerb=["K", "K"])]),
        dict(walk=[walk]),
    )


def test_require_a_written_id_then_follow_it() -> None:
    omitted, empty, absent, missing, cut, linked, fast, broken = replay(kerbs())
    assert omitted["findings"][0]["found"] is None
    assert empty["findings"][0]["found"] == []
    assert broken["findings"][0]["found"] is None
    for answer in (omitted, empty, broken):
        [issue] = answer["findings"]
        assert issue["severity"] == "error" and issue["row"] == 1
        [gap] = answer["gaps"]
        assert gap["reason"] == "schema" and gap["key"] == "walk.pace/W"
        assert gap["cause"] == issue["key"] == "schema.required_link/W@kerb"
        assert answer["passed"] == []
    for answer, reason in [(absent, "missing_table"), (cut, "outside_coverage")]:
        assert not answer["findings"] and not answer["passed"]
        [gap] = answer["gaps"]
        assert gap["reason"] == reason and gap["about"] == "kerb" and "cause" not in gap
    assert missing["findings"][0]["key"] == missing["gaps"][0]["cause"] == "schema.missing_target/W@kerb"
    assert linked["passed"] == ["walk.pace/W"]
    [finding] = fast["findings"]
    assert finding["key"] == "walk.pace/W" and finding["at"] == {"lon_ndeg": 120000, "lat_ndeg": 0}


def test_bad_walk_does_not_hide_a_good_one_or_forge_a_pass() -> None:
    use = copy(PARK)
    use.rules = [PARK.rule("walk.pace")]
    line = [[0, 0], [1000, 0]]
    rows = dict(
        crs=CRS,
        walk=[
            dict(id="A/B", geometry=line, kerb=None),
            dict(id="B", geometry=line, pace=101, kerb=["Y", "X"]),
            dict(id="C", geometry=line, pace=100, kerb=["X", "gone"]),
            dict(id="D", geometry=line, pace=100, kerb=["B"]),
            dict(id="E", geometry=line, pace=100, kerb=["X"]),
        ],
        kerb=[
            dict(id="X", geometry=[[0, 0, None], [10, 0, None]]),
            dict(id="Y", geometry=[[20, 0, None], [30, 0, None]]),
        ],
    )
    result = judge(use, rows, record_passes=True)
    assert not result["stopped"] and result["passed"] == ["walk.pace/E"]
    assert [(gap["key"], gap["cause"]) for gap in result["gaps"]] == [
        ("walk.pace/A%2FB", "schema.required_link/A%2FB@kerb"),
        ("walk.pace/C", "schema.missing_target/C@kerb"),
        ("walk.pace/D", "schema.wrong_link_kind/D@kerb"),
    ]
    [fast] = [finding for finding in result["findings"] if finding["rule"] == "walk.pace"]
    assert fast["key"] == "walk.pace/B" and fast["at"]["lon_ndeg"] == 20


def mountings() -> Rows:
    first = dict(id="Z", geometry=[[20000, 0], [21000, 0]], posts=["P"])
    last = dict(id="A", geometry=[[30000, 0], [31000, 0]], posts=["P"])
    return timeline(
        ["post.entries"],
        dict(post=[dict(id="P", geometry=[0, 0])], slide=[first, last], net=[]),
        dict(slide=[dict(first, posts=["P", "P"])]),
        dict(removed=["Z"]),
        dict(slide=[first]),
        dict(net=[dict(id="N", geometry=[[5000, 0], [6000, 0]], posts=["P"])]),
        dict(covers=dict(shell=SHELL)),
        dict(covers=None, net=None),
        dict(net=[], slide=[dict(id="Z", geometry=first["geometry"])]),
        dict(slide=[last, dict(first, age_group="invalid")]),
    )


def test_reverse_entries_in_live_row_order() -> None:
    first, repeated, one, moved, inherited, edge, missing, unknown, rejected = replay(mountings())
    assert one["passed"] == ["post.entries/P"]
    for result, count, pin in [(first, 2, 20000), (repeated, 3, 20000), (moved, 2, 30000), (inherited, 3, 5000)]:
        [finding] = result["findings"]
        assert (finding["measured"], finding["at"]["lon_ndeg"]) == (count, pin)
    for result, reason in [
        (edge, "outside_coverage"),
        (missing, "missing_table"),
        (unknown, "unknown_incoming"),
        (rejected, "schema"),
    ]:
        assert not result["passed"]
        [gap] = result["gaps"]
        assert gap["reason"] == reason
    assert rejected["gaps"][0]["cause"] == "schema.invalid_choice/Z@age_group"


def sheets() -> Rows:
    frame = dict(id="F", geometry=[[0, 0], [1000, 0]])
    return timeline(
        ["frame.sheet"],
        dict(slide=[frame], net=[]),
        dict(slide=[dict(frame, posts=[])]),
        dict(slide=[dict(frame, posts=["P"])]),
        dict(covers=dict(shell=SHELL), post=[]),
        dict(slide=[frame]),
    )


def bare_marks() -> Rows:
    # At the equator 179663 nanodegrees round to 20 m. The eastern
    # survey edges are just beyond 5 m and 15 m.
    def window(east: int) -> Rows:
        return dict(covers=dict(shell=[[-50000, -50000], [east, -50000], [east, 50000], [-50000, 50000]]))

    return timeline(
        ["chute.bare"],
        dict(chute=[dict(id="C", geometry=[[0, 0, None], [179663, 0, None]])], post=[]),
        window(45000),
        window(134750),
        dict(post=[dict(id="P", geometry=[4500, 0])]),
        dict(covers=None),
        dict(post=None),
    )


def walks() -> Rows:
    # The missing branch comes first. The other branch still needs to be walked.
    frame = dict(geometry=[[0, 0], [1000, 0]], posts=["P"])
    good = dict(frame, id="B", corner="one")
    remote = dict(frame, id="A", corner="away")
    return timeline(
        ["post.depth"],
        dict(
            covers=dict(shell=SHELL, incoming_m={"frame.posts": 2}),
            post=[dict(id="P", geometry=[0, 0])],
            net=[],
            slide=[remote, good],
            corner=[dict(id="one", part_of="two"), dict(id="two", part_of="three"), dict(id="three", part_of=None)],
        ),
        dict(slide=[dict(good, corner="two")]),
        dict(corner=[dict(id="away", part_of=None)]),
        dict(corner=[dict(id="away", part_of="one")]),
        dict(removed=["away"]),
        dict(covers=dict(shell=SHELL)),
    )


def aprons() -> Rows:
    pit = dict(id="A", geometry={"shell": [[-1000, 0], [-2000, 0], [-2000, 1000]]})
    east = [[-100000, -100000], [14500, -100000], [14500, 100000], [-100000, 100000]]
    return timeline(
        ["post.apron"],
        dict(
            post=[dict(id="P", geometry=[0, 0])],
            slide=[
                dict(id=key, geometry=[[x, -1000], [x, 1000]]) for key, x in [("L", -5000), ("R", 10000), ("C", -15000)]
            ],
            pit=[pit],
        ),
        dict(covers=dict(shell=SHELL, kinds={"pit": {"shell": east}})),
        dict(covers=dict(shell=east)),
        dict(covers=dict(shell=SHELL)),
        dict(removed=["A"]),
    )


def pairs() -> Rows:
    first = dict(id="A", geometry=[102000, 0])
    return timeline(
        ["post.pair"],
        dict(post=[first, dict(id="Z", geometry=[98000, 0])]),
        dict(covers=dict(shell=SHELL), removed=["A"]),
        dict(post=[first]),
        dict(covers=None),
        dict(post=[dict(id="A", geometry=[110000, 0])]),
        dict(covers=dict(shell=SHELL), post=[dict(id="A", geometry=[90000, 0]), dict(id="Z", geometry=[80000, 0])]),
    )


def replay(case: Rows) -> list[Rows]:
    steps = case["steps"]
    with closing(Map.of_rows(PARK.schema, steps[0]["data"])) as on:
        live = Live(on, [PARK.rule(name) for name in case["names"]], record_passes=True)
        try:
            for i, step in enumerate(steps):
                if i:
                    live.change(step["edit"])
                expected = step["expected"]
                out = live.outcome()
                assert out.findings == expected["findings"]
                assert out.gaps == expected["gaps"]
                assert out.passed == expected["passed"]
        finally:
            for rule in live.judges:
                rule.close()
    return [step["expected"] for step in steps]


def test_a_windowed_destination_can_be_absent_without_a_data_fault() -> None:
    bad, cut, world, added, gone, restored, absent, claimed, empty, back = replay(installations())
    assert absent == claimed
    assert absent["findings"] == []
    assert absent["passed"] == ["frame.posts/F"]
    assert [(g["key"], g["reason"], g["about"]) for g in absent["gaps"]] == [
        ("post.near/F/P", "missing_table", "post"),
        ("post.near/F/Q", "missing_table", "post"),
    ]
    assert [f["rule"] for f in empty["findings"]] == ["schema.missing_target"]
    assert back == bad
    assert bad == world == restored
    assert cut == gone
    [issue] = bad["findings"]
    assert issue["key"] == bad["gaps"][0]["cause"] == "schema.missing_target/F@posts"
    assert not cut["findings"]
    [gap] = cut["gaps"]
    assert gap == dict(
        rule="post.near", key="post.near/F/Q", subjects=["F", "Q"], code="G012", reason="outside_coverage", about="post"
    )
    assert bad["passed"] == cut["passed"] == ["frame.posts/F", "post.near/F/P"]
    assert not added["gaps"] and not added["findings"]
    assert added["passed"] == [*cut["passed"], "post.near/F/Q"]


def test_an_empty_sheet_is_supplied_even_without_a_post_table() -> None:
    absent, blank, filled, cut, removed = replay(sheets())
    assert absent == removed
    assert not absent["passed"] and not absent["findings"]
    assert [(g["key"], g["reason"], g["about"]) for g in absent["gaps"]] == [("frame.sheet/F", "missing_link", "F")]
    assert [(f["key"], f["measured"]) for f in blank["findings"]] == [("frame.sheet/F", 0)]
    assert not blank["passed"] and not blank["gaps"]
    assert filled == cut
    assert filled["passed"] == ["frame.sheet/F"] and not filled["findings"] and not filled["gaps"]


def test_only_complete_circles_contribute_to_the_count() -> None:
    case = bare_marks()
    full, short, wide, supported, restored, absent = replay(case)
    key = "chute.bare/C"
    for result, count in [(full, 21), (wide, 15), (supported, 13), (restored, 19)]:
        [finding] = result["findings"]
        assert (finding["key"], finding["measured"]) == (key, count)
        assert finding.get("bound") == ("lower" if result in (wide, supported) else None)
        assert not result["gaps"] and not result["passed"]
    for result, reason in [(short, "outside_coverage"), (absent, "missing_table")]:
        [gap] = result["gaps"]
        assert (gap["key"], gap["reason"], gap["about"]) == (key, reason, "post")
        assert not result["findings"] and not result["passed"]

    for step in case["steps"]:
        with (
            closing(Map.of_rows(PARK.schema, step["data"])),
            closing(Judge(PARK.schema, PARK.rule("chute.bare"))) as rule,
        ):
            rule.remember()
            whole = rule.all(record_passes=True)
            core.judge_passes(rule.number, 1)
            [chute] = core.subjects(rule.judges)
            rule.some([chute])
            assert vars(rule.said()[0]) == vars(whole)
            assert vars(rule.again(chute)[0]) == vars(whole)


@pytest.mark.parametrize("answer", ["exact", "nothing", "upper", "other_lower", "discard"])
def test_ignoring_an_uncovered_circle_keeps_the_gap(answer: str) -> None:
    def careless(chute: Chute) -> Measured:
        assert near_if_covered(Post, chute.end(), meters(1)) is None
        if answer == "nothing":
            return Measured.nothing()
        if answer == "upper":
            return Measured(0).upper_bound("missing_link", chute)
        if answer == "other_lower":
            return Measured(6).lower_bound("missing_link", chute)
        if answer == "discard":
            Measured(6).so_far()
        return Measured(0)

    loaded = copy(PARK.rule("chute.bare"))
    loaded.judge = careless
    rows = bare_marks()["steps"][1]["data"]
    with closing(Map.of_rows(PARK.schema, rows)), closing(Judge(PARK.schema, loaded)) as rule:
        out = rule.all(record_passes=True)
        [gap] = out.gaps
        assert (gap["reason"], gap["about"]) == ("outside_coverage", "post")
        assert not out.findings and out.passed == []


def test_one_known_branch_can_settle_a_walk() -> None:
    certain, short, known, longer, gone, incoming = replay(walks())
    assert short == gone
    for snapshot, n in [(certain, 3), (longer, 4)]:
        [finding] = snapshot["findings"]
        assert (finding["key"], finding["bound"], finding["measured"]) == ("post.depth/P", "lower", n)
        assert not snapshot["gaps"] and not snapshot["passed"]
    for snapshot, table in [(short, "corner"), (incoming, "net")]:
        [gap] = snapshot["gaps"]
        assert (gap["key"], gap["reason"], gap["about"]) == ("post.depth/P", "outside_coverage", table)
        assert not snapshot["findings"] and not snapshot["passed"]
    assert known["passed"] == ["post.depth/P"]


def test_the_middle_search_alone_leaves_the_pit_survey() -> None:
    full, cut, smaller, restored, clear = replay(aprons())
    assert full == restored
    assert full["passed"] == ["post.apron/P@C", "post.apron/P@R"]
    assert cut["findings"] == full["findings"]
    assert [f["key"] for f in cut["findings"]] == ["post.apron/P@L"]
    assert cut["passed"] == ["post.apron/P@C"]
    for snapshot, key, table in [(cut, "post.apron/P@R", "pit"), (smaller, "post.apron/P", "slide")]:
        [gap] = snapshot["gaps"]
        assert (gap["key"], gap["reason"], gap["about"]) == (key, "outside_coverage", table)
    assert not smaller["passed"] and not smaller["findings"]
    assert clear["passed"] == ["post.apron/P@C", "post.apron/P@L", "post.apron/P@R"]


def test_the_earlier_post_can_be_outside_the_map() -> None:
    case = pairs()
    full, cut, extra, restored, apart, inner = replay(case)
    assert full == restored
    assert [f["key"] for f in full["findings"]] == ["post.pair/A@Z"]
    for snapshot, ends in [(cut, "Z"), (extra, "AZ"), (inner, "A")]:
        assert not snapshot["findings"] and not snapshot["passed"]
        assert [(g["key"], g["reason"], g["about"]) for g in snapshot["gaps"]] == [
            ("post.pair/" + end, "outside_coverage", "post") for end in ends
        ]
    assert apart["passed"] == ["post.pair/A@Z"]

    # The inner search can see A. Selecting only Z is different from
    # judging both ends in pieces, where A has a job of its own.
    with (
        closing(Map.of_rows(PARK.schema, case["steps"][-1]["data"])),
        closing(Judge(PARK.schema, PARK.rule("post.pair"))) as rule,
    ):
        core.judge_passes(rule.number, 1)
        later = next(t for t in core.subjects(rule.judges) if core.id_of(t) == "Z")
        selected, _ = rule.again(later)
        assert selected.passed == []
        [gap] = selected.gaps
        assert (gap["key"], gap["reason"], gap["about"]) == ("post.pair/A@Z", "owner_not_selected", "A")


if __name__ == "__main__":
    print(
        json.dumps(
            [
                ordered(),
                sideways(),
                installations(),
                walks(),
                aprons(),
                pairs(),
                bare_marks(),
                sheets(),
                kerbs(),
                mountings(),
            ]
        )
    )
