"""A broken row is never evidence of an empty list."""

import json
import os
import random
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map, Outcome

PARK = Use(Path("tests/park"))


def test_an_unnamed_frame_can_still_change_a_count() -> None:
    data = json.loads(Path("tests/park/single.json").read_text())
    data["slide"].append(7)
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.load"))) as rule:
        assert on.findings[0]["row"] == 2
        assert rule.all().gaps[0]["subjects"][0] == "P"


def test_bad_edit_and_repair() -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    rules = [PARK.rule(name) for name in ("post.room", "post.load", "post.near")]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        live = Live(on, rules)
        first = live.outcome()
        assert not on.findings
        frame = rows["slide"][0]
        defects: list[dict[str, Any]] = [
            {"age_group": "misspelled"},
            {"geometry": [[0, 0]]},
            {"posts": [1]},
            {"posts": ["gone"]},
            {"geometry": [[0, 100000000000], [1, 0]]},
        ]
        for bad in defects:
            live.change({"crs": "OGC:CRS84", "slide": [{**frame, **bad}]})
            assert len(on.findings) == 1
            outcome = live.outcome()
            gaps = {g["rule"] for g in outcome.gaps}
            if bad == {"posts": ["gone"]}:
                assert gaps == {"post.near"}
                assert any(f["key"] == "post.room/P%40%2F%25@A%40%2F%25" for f in outcome.findings)
            else:
                assert gaps >= {"post.room", "post.load", "post.near"}
                assert not any(f["rule"] == "post.room" and f["subjects"][0] == "P@/%" for f in outcome.findings)
            live.change({"crs": "OGC:CRS84", "slide": [frame]})
            assert not on.findings
            assert vars(live.outcome()) == vars(first)


def test_an_edit_that_is_refused_is_atomic() -> None:
    rows = json.loads(Path("tests/park/single.json").read_text())
    with closing(Map.of_rows(PARK.schema, rows)) as on, closing(Judge(PARK.schema, PARK.rule("post.near"))) as rule:
        before = rule.all()
        with pytest.raises(SchemaError):
            on.change({"crs": "OGC:CRS84", "post": [7], "removed": ["S"], "slyde": []})
        assert not on.findings
        assert vars(rule.all()) == vars(before)


@pytest.mark.parametrize("reverse", [False, True])
def test_neither_copy_wins(reverse: bool) -> None:
    rows: dict[str, Any] = json.loads(Path("tests/park/single.json").read_text())
    rows["post"].append({"id": "P", "geometry": [0, 0]})
    if reverse:
        rows["post"].reverse()
    with closing(Map.of_rows(PARK.schema, rows)) as on, closing(Judge(PARK.schema, PARK.rule("post.near"))) as rule:
        assert [p["subjects"][0] for p in on.findings] == ["P", "P"]
        out = rule.all()
        assert not out.findings
        assert [(g["key"], g["about"]) for g in out.gaps] == [("post.near/S/P", "P")]
        on.change({"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [10000, 10000], "age_group": None}]})
        assert not on.findings
        assert rule.all().findings[0]["key"] == "post.near/S/P"


def test_duplicate_in_another_kind_and_both_reverse_lists() -> None:
    data = json.loads(Path("tests/park/three.json").read_text())
    data["net"] = [{**data["slide"][0], "posts": ["P@/%"]}]
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.load"))) as rule:
        assert {(p["kind"], p["subjects"][0]) for p in on.findings} == {("slide", "A@/%"), ("net", "A@/%")}
        assert [(g["subjects"][0], g["about"]) for g in rule.all().gaps] == [("P@/%", "A@/%"), ("Q", "A@/%")]


def test_the_missing_parent_cannot_select_a_passing_limit() -> None:
    data = {
        "crs": "OGC:CRS84",
        "units": {"net": {"tested_with": "kg"}},
        "corner": [{"id": "old", "part_of": None}, {"id": "path", "part_of": "old"}],
        "net": [{"id": "N", "geometry": [[0, 0], [1, 1]], "age_group": "all", "tested_with": 500, "corner": "path"}],
    }
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("net.tested"))) as rule:
        assert not rule.all().gaps
        on.change({"crs": "OGC:CRS84", "corner": [{"id": "old", "part_of": 7}]})
        gap = rule.all().gaps[0]
        assert (gap["subjects"][0], gap["about"]) == ("N", "old")


def test_known_location_rules_out_distant_searches() -> None:
    data = json.loads(Path("tests/park/three.json").read_text())
    data["slide"][0]["age_group"] = "unknown"
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.room"))) as rule:
        out = rule.all()
        assert [(g["subjects"][0], g["about"]) for g in out.gaps] == [("P@/%", "A@/%")]
        assert not out.findings
        on.change({"crs": "OGC:CRS84", "slide": [{"id": "A@/%", "posts": ["Q"]}]})
        assert {g["subjects"][0] for g in rule.all().gaps} == {"P@/%", "Q"}


def test_a_cross_kind_collision_has_one_job_with_all_link_occurrences() -> None:
    data = json.loads(Path("tests/park/three.json").read_text())
    data["net"] = [{**data["slide"][0], "posts": ["P@/%", "P@/%"]}]
    with closing(Map.of_rows(PARK.schema, data)) as on, closing(Judge(PARK.schema, PARK.rule("post.near"))) as rule:
        assert len(on.findings) == 2
        gaps = [g for g in rule.all().gaps if g["subjects"][0] == "A@/%"]
        assert sorted(g["key"] for g in gaps) == [
            "post.near/A%40%2F%25/P%40%2F%25",
            "post.near/A%40%2F%25/P%40%2F%25",
            "post.near/A%40%2F%25/Q",
        ]
        assert all(g["reason"] == "schema" and g["cause"] in {f["key"] for f in on.findings} for g in gaps)


@pytest.mark.parametrize("tied", [False, True])
def test_only_the_read_prefix_of_a_search_is_needed(tied: bool) -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    closest, next_one = rows["slide"][:2]
    if tied:
        next_one["geometry"] = closest["geometry"]
    rules = [PARK.rule(name) for name in ("post.clear", "post.room")]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        live = Live(on, rules)
        before = live.outcome()
        [certain] = [f for f in before.findings if f["rule"] == "post.clear"]
        assert certain["subjects"] == ["P@/%", closest["id"]]
        live.change({"crs": "OGC:CRS84", "slide": [{**next_one, "age_group": "unknown"}]})
        # A comes before B even on a tie. Only post.room needs both rows.
        assert [f for f in live.outcome().findings if not f["rule"].startswith("schema.")] == [certain]
        assert [(g["rule"], g["about"]) for g in live.outcome().gaps] == [("post.room", next_one["id"])]
        live.change({"crs": "OGC:CRS84", "slide": [next_one, {**closest, "age_group": "unknown"}]})
        assert all(f["rule"].startswith("schema.") for f in live.outcome().findings)
        assert {g["rule"] for g in live.outcome().gaps} == {"post.clear", "post.room"}


def test_an_unknown_unit_costs_only_the_column() -> None:
    data = json.loads(Path("tests/park/single.json").read_text())
    net = {**data["slide"].pop(), "tested_with": 1, "corner": None}
    data.update(net=[net], units={"net": {"tested_with": "stones"}})
    with closing(Map.of_rows(PARK.schema, data)) as on:
        live = Live(on, [PARK.rule(name) for name in ("net.tested", "post.near")])
        [problem] = on.findings
        assert (problem["rule"], problem["key"], problem["found"]) == (
            "schema.invalid_unit",
            "schema.invalid_unit/S@tested_with",
            "stones",
        )
        assert [f["key"] for f in live.outcome().findings] == ["post.near/S/P", problem["key"]]
        assert [g["cause"] for g in live.outcome().gaps] == [problem["key"]]
        override = '["schema.invalid_unit"]\nseverity = "warning"\nwhy = "Scales being replaced"'
        [check] = json.loads(core.validation(override))["findings"]
        assert check["key"] == problem["key"] and check["severity"] == "warning"
        live.change({"crs": "OGC:CRS84", "units": {"net": {"tested_with": "kg"}}, "net": [net]})
        assert not on.findings and not live.outcome().gaps
        assert len(live.outcome().findings) == 2


def test_an_edit_restores_the_id_of_an_anonymous_row() -> None:
    rows = json.loads(Path("tests/park/single.json").read_text())
    rows["net"] = []
    slide = rows["slide"][0].copy()
    del rows["slide"][0]["id"]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        live = Live(on, [PARK.rule("post.near"), PARK.rule("post.load")])
        assert not on.findings[0]["subjects"]
        live.change({"crs": "OGC:CRS84", "slide": [], "post": rows["post"]})
        assert on.findings and live.outcome().gaps
        live.change({"crs": "OGC:CRS84", "slide": [{**slide, "id": "T", "geometry": [[0, 100], [20000, 100]]}]})
        assert on.findings and live.outcome().gaps
        live.change({"crs": "OGC:CRS84", "slide": [slide], "removed": ["T"]})
        assert not on.findings and not live.outcome().gaps
        assert [f["key"] for f in live.outcome().findings] == ["post.near/S/P"]


def test_anonymous_edits_cannot_replace_each_other() -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    close, far = rows.pop("slide")[:2]
    del close["id"], far["id"]
    far["geometry"] = [[-10000, 60000], [10000, 60000]]
    with closing(Map.of_rows(PARK.schema, {**rows, "slide": []})) as on:
        live = Live(on, [PARK.rule("post.clear"), PARK.rule("post.near")])
        live.change({"crs": "OGC:CRS84", "slide": [close]})
        first = live.outcome()
        live.change({"crs": "OGC:CRS84", "slide": [far]})
        assert first.gaps and all(gap in live.outcome().gaps for gap in first.gaps)
        assert len({p["key"] for p in on.findings}) == 2
        live.change({"crs": "OGC:CRS84", "slide": [{**close, "id": "S"}]})
        assert len(on.findings) == 1
        assert live.outcome().findings[0]["measured"] == 498


def test_one_named_row_can_only_repair_one_identical_anonymous_object() -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    slide = rows.pop("slide")[0]
    del slide["id"]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        for _ in range(2):
            on.change({"crs": "OGC:CRS84", "slide": [slide]})
        on.change({"crs": "OGC:CRS84", "slide": [{**slide, "id": "other", "posts": ["P@/%"]}]})
        assert len(on.findings) == 2
        for _ in range(2):
            on.change({"crs": "OGC:CRS84", "slide": [{**slide, "id": "S"}]})
            assert len(on.findings) == 1
        on.change({"crs": "OGC:CRS84", "slide": [{**slide, "id": "T"}]})
        assert not on.findings


def test_anonymous_chutes_distinguish_unmeasured_and_wrong_heights() -> None:
    unmeasured = {"geometry": [[0, 0, None], [30000, 0, 0]], "is_wet": False}
    wrong = {"geometry": [[0, 0, "bad"], [30000, 0, 0]], "is_wet": False}
    with closing(Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", "chute": [unmeasured, wrong]})) as on:
        live = Live(on, [PARK.rule("chute.grade")])
        # Repair the second occurrence first. The two lines have identical packed samples.
        live.change({"crs": "OGC:CRS84", "chute": [{**wrong, "id": "west"}]})
        cause = "schema.height/west@geometry"
        assert {f["key"] for f in on.findings} == {"schema.invalid_id/chute/1@id", cause}
        live.change({"crs": "OGC:CRS84", "chute": [{**unmeasured, "id": "east"}]})
        report = live.outcome()
        assert [f["key"] for f in report.findings] == [cause]
        assert [(g["about"], g["reason"], g.get("cause")) for g in report.gaps] == [
            ("east", "missing_height", None),
            ("west", "schema", cause),
        ]
        live.change({"crs": "OGC:CRS84", "chute": [{**unmeasured, "id": "west"}]})
        assert not live.outcome().findings
        assert [g["reason"] for g in live.outcome().gaps] == ["missing_height", "missing_height"]


def test_stream_of_anonymous_edits_matches_all_occurrences_together() -> None:
    rules = [PARK.rule(name) for name in ("post.clear", "post.room", "post.load")]
    posts = [{"id": name, "geometry": [x, 0]} for name, x in zip("PQR", (0, 80000, 160000))]
    independent = [Judge(PARK.schema, rule) for rule in rules]
    for seed in range(int(os.environ.get("PARK_EDITS", "16"))):
        rng = random.Random(seed)
        rows: dict[str, Any] = {"crs": "OGC:CRS84", "post": posts, "net": [], "slide": []}
        pending: list[tuple[str, int]] = []
        with closing(Map.of_rows(PARK.schema, rows)) as on:
            live = Live(on, rules)
            for step in range(12):
                batch: list[Any] = []
                if step > 1 and pending and rng.randrange(4) == 0:
                    table, index = pending.pop(rng.randrange(len(pending)))
                    named = {**rows[table][index], "id": f"frame{step}"}
                    rows[table][index] = named
                    batch.append(named)
                else:
                    table = rng.choice(("net", "slide"))
                    for _ in range(rng.randint(1, 3)):
                        x = rng.choice((0, 80000, 160000, 500000))
                        y = rng.randrange(100, 15000)
                        row = {"geometry": [[x - 5000, y], [x + 5000, y]], "posts": [rng.choice("PQR")]}
                        if seed % 8 == 0 and step == 6:
                            batch.append(7)
                        else:
                            pending.append((table, len(rows[table]) + len(batch)))
                            batch.append(rng.choice([row, {**row, "id": None}, {**row, "id": ""}]))
                    rows[table].extend(batch)
                live.change({"crs": "OGC:CRS84", table: batch})
                # A fresh snapshot numbers anonymous rows differently. Compare
                # the full findings and the jobs left without a verdict.
                expected = Outcome()
                with closing(Map.of_rows(PARK.schema, rows)) as fresh:
                    for judge in independent:
                        expected.add(judge.all())
                    count = len(fresh.findings)
                actual = live.outcome()
                judged = [f for f in actual.findings if not f["rule"].startswith("schema.")]
                assert judged == expected.sorted().findings, (seed, step)
                assert [g["key"] for g in actual.gaps] == [g["key"] for g in expected.gaps], (seed, step)
                assert len({p["key"] for p in on.findings}) == len(on.findings) == count
            for judge in live.judges:
                judge.close()
    for judge in independent:
        judge.close()


def test_clearance_depends_on_the_named_supports_not_their_contents() -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        live = Live(on, [PARK.rule("post.clear"), PARK.rule("post.room"), PARK.rule("post.near")])
        first = [f for f in live.outcome().findings if f["rule"] == "post.clear"]
        assert [f["measured"] for f in first] == [498]
        live.change({"crs": "OGC:CRS84", "post": [{**rows["post"][1], "age_group": "invalid"}]})
        assert [f for f in live.outcome().findings if f["rule"] == "post.clear"] == first
        assert any(g["rule"] == "post.near" and g["about"] == "Q" for g in live.outcome().gaps)
        live.change({"crs": "OGC:CRS84", "post": [{**rows["post"][1], "geometry": [0, 91000000000]}]})
        assert not any(f["rule"] == "post.clear" for f in live.outcome().findings)


def test_presence_and_membership_can_use_ids_without_following_the_links() -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    park = PARK.schema.module
    supports, carries = park.Frame.posts.number, park.Post.carries.number
    rows["slide"][0]["posts"].append("P@/%")
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        frame, second, _ = core.things(PARK.schema.kinds.index(park.Slide))
        post, other = core.things(PARK.schema.kinds.index(park.Post))
        assert core.links_to(post, carries, frame) == 1
        assert core.links_to(post, carries, second) == 0
        assert core.links_to(other, carries, second) == 1
        on.change({"crs": "OGC:CRS84", "post": [{**rows["post"][1], "age_group": "invalid"}]})
        assert core.links_to(frame, supports, post) == 1
        assert core.links_to(second, supports, post) == 0
        assert park.Slide(second).knows(park.Frame.posts)
        with pytest.raises(ValueError, match="blocked"):
            core.link_count(frame, supports)
        core.begin(frame, -1)
        with pytest.raises(ValueError, match="blocked"):
            core.link_at(frame, supports, 0)
        rows["slide"][1]["posts"] = []
        on.change({"crs": "OGC:CRS84", "slide": [rows["slide"][1]]})
        assert park.Slide(second).knows(park.Frame.posts)
        assert park.Slide(second).written(park.Frame.posts) == 0
        assert core.links_to(second, supports, post) == -1
        del rows["slide"][1]["posts"]
        on.change({"crs": "OGC:CRS84", "slide": [rows["slide"][1]]})
        assert core.links_to(second, supports, post) == -1
        assert not park.Slide(second).knows(park.Frame.posts)
        with pytest.raises(ValueError, match="blocked"):
            core.links_to(post, carries, second)


def test_replaying_a_rejected_or_removed_id_cannot_claim_a_second_occurrence() -> None:
    rows = json.loads(Path("tests/park/three.json").read_text())
    slide = rows.pop("slide")[0]
    del slide["id"]
    slide["age_group"] = "typo"
    with closing(Map.of_rows(PARK.schema, {**rows, "slide": [slide, slide]})) as on:
        for _ in range(2):
            on.change({"crs": "OGC:CRS84", "slide": [{**slide, "id": "S"}]})
            assert len(on.findings) == 2
        on.change({"crs": "OGC:CRS84", "removed": ["S"]})
        on.change({"crs": "OGC:CRS84", "slide": [{**slide, "id": "S"}]})
        on.change({"crs": "OGC:CRS84", "slide": [{**slide, "id": "S", "age_group": None}]})
        assert len(on.findings) == 1 and not on.findings[0]["subjects"]


def test_an_id_only_named_in_a_link_can_still_repair_an_object() -> None:
    rows = json.loads(Path("tests/park/single.json").read_text())
    post = rows["post"][0].copy()
    del rows["post"][0]["id"]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        assert len(on.findings) == 2
        on.change({"crs": "OGC:CRS84", "post": [post]})
        assert not on.findings
