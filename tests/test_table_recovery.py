"""The same park as columns or JSON must give the same findings and no extra passes."""

from __future__ import annotations

import math
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.ext.tables import Table, open_map, to_arrow
from loxodrome.rules import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map, Outcome

park = Use(Path("tests/park"))
crs = "OGC:CRS84"


def compare(rows: dict[str, Any], rules: list[str], **tables: Any) -> list[dict[str, Any]]:
    def report(on: Map, *, table: bool = False) -> list[Any]:
        on.use()
        findings = on.findings
        results: list[Any] = [findings]
        items = findings.copy()
        for rule in rules:
            with closing(Judge(park.schema, park.rule(rule))) as judge:
                out = judge.all(record_passes=True)
                results.append(vars(out))
                items.extend(out.findings)
                items.extend(out.gaps)
        # Check the extra table identities before comparing the common report.
        if table:
            for item in items:
                sources = item.pop("sources")
                assert len(sources) == max(1, len(item["subjects"]))
                for source, subject in zip(sources, item["subjects"]):
                    if source is not None:
                        assert str(source["id"]) == subject
        return results

    with closing(Map.of_rows(park.schema, {"crs": crs, **rows})) as expected:
        with closing(open_map(park.schema, recover=True, **tables)) as actual:
            assert report(actual, table=True) == report(expected)
            return actual.findings


def test_chunks_rejected_target_repeats_and_an_unrelated_finding() -> None:
    pa = pytest.importorskip("pyarrow")
    s = pytest.importorskip("shapely")
    point = s.Point(0.00001, 0.00001).wkb
    line = s.LineString([(0, 0), (0.00002, 0)]).wkb
    posts = pa.table(
        {
            "tag": [1, 2, 3, 3],
            "foot": [point] * 4,
            "age_group": pa.chunked_array([["all"], ["big", "all", "all"]]),
        }
    )
    slide = pa.table({"id": ["S", "T"], "geometry": [line] * 2, "posts": [[1, 2], [4]]})
    tables: dict[str, Any] = dict(post=Table(posts, id="tag", geometry="foot", crs=crs), slide=Table(slide, crs=crs))
    with pytest.raises(SchemaError):
        open_map(park.schema, **tables)
    rows = {
        "post": [
            {"id": code, "geometry": [10000, 10000], "age_group": group}
            for code, group in zip("1233", ["all", "big", "all", "all"])
        ],
        "slide": [
            {"id": key, "geometry": [[0, 0], [20000, 0]], "posts": ids}
            for key, ids in [("S", ["1", "2"]), ("T", ["4"])]
        ],
    }
    found = compare(rows, ["post.near", "post.load", "post.clear"], **tables)
    assert {item["row"] for item in found if item["kind"] == "post"} == {2, 3, 4}


def test_height_plan_and_invalid_choice_keep_their_own_evidence() -> None:
    s = pytest.importorskip("shapely")
    chutes = Table(
        {
            "id": ["C", "D"],
            "path": [s.LineString([(0, 0, 2), (0.00001, 0, -math.inf)]), s.LineString([(0, 0, 2), (0.00001, 0, 0)])],
        },
        geometry="path",
        z="m",
        crs=crs,
    )
    posts = Table({"id": ["A", "B"], "geometry": [s.Point(0, 91), s.Point(0, 1)]}, crs=crs)
    rows = {
        "chute": [
            {"id": "C", "geometry": [[0, 0, 2000], [10000, 0, "invalid"]]},
            {"id": "D", "geometry": [[0, 0, 2000], [10000, 0, 0]]},
        ],
        "post": [{"id": "A", "geometry": [0, 91000000000]}, {"id": "B", "geometry": [0, 1000000000]}],
    }
    found = compare(rows, ["chute.steep", "post.clear"], chute=chutes, post=posts)
    assert {item["rule"] for item in found} == {"schema.geometry", "schema.height"}
    assert [item["row"] for item in found] == [1, 1]


def test_units_null_policy_and_bad_identity() -> None:
    s = pytest.importorskip("shapely")
    pit = s.Polygon([(0, 0), (0.00001, 0), (0, 0.00001)])
    data: dict[str, Any] = {"id": ["P", "Q", None], "depth": [1, None, 0], "geometry": [pit] * 3}
    rows = {
        "units": {"pit": {"depth": "bucket"}},
        "pit": [
            {"id": code, "depth": depth, "geometry": {"shell": [[0, 0], [10000, 0], [0, 10000]]}}
            for code, depth in zip(data["id"], data["depth"])
        ],
    }
    table = Table(data, crs=crs, units={"depth": "bucket"}, nulls={"depth": "none"})
    found = compare(rows, ["pit.size"], pit=table)
    assert "schema.invalid_unit" in {item["rule"] for item in found}
    with pytest.raises(SchemaError, match="null"):
        open_map(park.schema, recover=True, pit=Table(data, crs=crs, units={"depth": "m"}))
    with pytest.raises(SchemaError, match="crs"):
        open_map(park.schema, recover=True, pit=Table(data, units={"depth": "m"}))
    with pytest.raises(SchemaError, match="length"):
        open_map(park.schema, recover=True, pit=Table({**data, "depth": [1]}, crs=crs, units={"depth": "m"}))


def test_invalid_native_and_broken_wkb_reserve_source_rows() -> None:
    pa = pytest.importorskip("pyarrow")
    from tests.test_table_formats import _native, point

    coords = pa.array([(120, 4), None, (120, 4)], type=pa.struct([("x", pa.float64()), ("y", pa.float64())]))
    native = _native("point", coords)
    wkb = Table(pa.table({"id": [0, 1, 2], "geometry": [point, b"bad", point]}), crs=crs)
    point_row = [120000000000, 4000000000]
    for table in (native, wkb):
        rows = {
            "post": [
                {"id": "0", "geometry": point_row},
                {"id": "1", "geometry": None if table is native else []},
                {"id": "2", "geometry": point_row},
            ]
        }
        [problem] = compare(rows, ["post.clear"], post=table)
        assert problem["row"] == 2 and problem["rule"] == "schema.geometry"


def test_a_second_geometry_cannot_replace_a_bad_outline() -> None:
    pytest.importorskip("numpy")
    data = {"id": ["P"], "outline": [(0, 91)], "geometry": [[0, 0]]}
    with pytest.raises(SchemaError, match="post.geometry.*already supplied as outline"):
        open_map(park.schema, recover=True, post=Table(data, geometry="outline", crs=crs))


def test_valid_dateline_and_pole_coordinates_survive_recovery() -> None:
    pa = pytest.importorskip("pyarrow")
    s = pytest.importorskip("shapely")
    points = [s.Point(180, 4), s.Point(120, 90), s.Point(0, 91), s.Point(181, 0), s.Point(0, 90.0000000001)]
    chunks = pa.chunked_array([[p.wkb for p in points[:2]], [p.wkb for p in points[2:]]])
    table = Table(
        pa.table({"id": ["D", "P", "Q", "R", "S"], "geometry": chunks}),
        crs=crs,
    )
    rows = {
        "post": [
            {"id": "D", "geometry": [-180000000000, 4000000000]},
            {"id": "P", "geometry": [0, 90000000000]},
            {"id": "Q", "geometry": [0, 91000000000]},
            {"id": "R", "geometry": [181000000000, 0]},
            {"id": "S", "geometry": []},
        ]
    }
    problems = compare(rows, ["post.clear"], post=table)
    assert [item["row"] for item in problems] == [3, 4, 5]


def test_non_spatial_rows_need_no_extra_dependencies() -> None:
    data = {"id": [1, 2, 3], "number": ["ok", "bad", None], "kinds": [[2], [], None]}
    rows = {
        "property": [
            {"id": "1", "number": "ok", "kinds": ["2"]},
            {"id": "2", "number": "bad", "kinds": []},
            {"id": "3"},
        ]
    }
    [problem] = compare(rows, [], property=Table(data, nulls={"number": "unknown", "kinds": "unknown"}))
    assert problem["row"] == 2 and problem["rule"] == "schema.invalid_choice"
    assert problem["sources"] == [{"kind": "property", "id": 2}]


def test_nonfinite_ids_and_links_do_not_refuse_or_complete_a_map() -> None:
    data = {"id": [1, math.nan, 3], "kinds": [[math.inf], [], []]}
    rows = {
        "property": [
            {"id": "1", "kinds": [{"nonfinite": "inf"}]},
            {"id": {"nonfinite": "nan"}, "kinds": []},
            {"id": "3", "kinds": []},
        ]
    }
    found = compare(rows, [], property=data)
    assert {item["rule"] for item in found} == {"schema.invalid_link", "schema.invalid_id"}


def test_anonymous_and_duplicate_frames_block_the_same_links_and_searches_as_json() -> None:
    s = pytest.importorskip("shapely")
    line = s.LineString([(0, 0), (0.00002, 0)])
    frames = {"id": ["ok", None, None, "twice"], "geometry": [line] * 4, "posts": [["P"], ["P"], ["Q"], ["P"]]}
    other = {"id": ["twice"], "geometry": [line], "posts": [["Q"]]}
    posts = {"id": ["P", "Q"], "geometry": [s.Point(0, 0), s.Point(0.00001, 0)]}

    def as_rows(table: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {"id": key, "geometry": [[0, 0], [20000, 0]], "posts": links}
            for key, links in zip(table["id"], table["posts"])
        ]

    rows = {
        "slide": as_rows(frames),
        "net": as_rows(other),
        "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": [10000, 0]}],
    }
    found = compare(
        rows,
        ["post.load", "post.room", "post.near"],
        slide=Table(frames, crs=crs),
        net=Table(other, crs=crs),
        post=Table(posts, crs=crs),
    )
    assert {(f["kind"], f["row"]) for f in found} == {("slide", 2), ("slide", 3), ("slide", 4), ("net", 1)}


def test_prefixed_links_survive_recovery_until_a_post_arrives() -> None:
    s = pytest.importorskip("shapely")
    post = Table({"id": [1], "geometry": [s.Point(0, 0)]}, prefix="P/", crs=crs)
    slide = Table(
        {"id": [1], "geometry": [s.LineString([(0, 0), (0.00001, 0)])], "posts": [[1, 2, 1]], "corner": [1]},
        prefix="S@",
        crs=crs,
    )
    corner = Table({"id": [1]}, prefix="C")
    with (
        closing(open_map(park.schema, recover=True, post=post, slide=slide, corner=corner)) as on,
        closing(Judge(park.schema, park.rule("post.near"))) as near,
        closing(Judge(park.schema, park.rule("frame.posts"))) as count,
    ):
        [issue] = on.findings
        assert issue["key"] == "schema.missing_target/S%401@posts"
        assert issue["sources"] == [{"kind": "slide", "id": 1}]
        [finding] = count.all().findings
        assert finding["sources"] == [{"kind": "slide", "id": 1}]
        assert finding["measured"] == 3
        before = near.all(record_passes=True)
        assert before.passed == ["post.near/S%401/P%2F1"] * 2
        [gap] = before.gaps
        assert gap["cause"] == issue["key"]
        assert gap["about"] == "P/2"
        assert gap["sources"] == [{"kind": "slide", "id": 1}, None]
        on.change({"crs": crs, "post": [{"id": "P/2", "geometry": [0, 0]}]})
        assert not on.findings
        assert near.all(record_passes=True).passed == [*before.passed, "post.near/S%401/P%2F2"]


@pytest.mark.parametrize("prefix", ["P/@#", ""])
def test_rejected_integer_keeps_its_source_on_the_map_and_both_ends_of_a_gap(prefix: str) -> None:
    s = pytest.importorskip("shapely")
    pa = pytest.importorskip("pyarrow")
    number = 2**63 + 17
    posts = pa.table(
        {"id": pa.array([number], type=pa.uint64()), "geometry": [s.Point(0, 0).wkb], "age_group": ["big"]}
    )
    slide = Table({"id": ["05"], "geometry": [s.LineString([(0, 0), (0, 1e-5)])], "posts": [[number]]}, crs=crs)
    with (
        closing(open_map(park.schema, recover=True, post=Table(posts, prefix=prefix, crs=crs), slide=slide)) as on,
        closing(Judge(park.schema, park.rule("post.near"))) as near,
        closing(Judge(park.schema, park.rule("post.clear"))) as clear,
    ):
        [issue] = on.findings
        out = clear.all()
        [gap] = out.gaps
        [link] = near.all().gaps
    post = {"kind": "post", "id": number}
    assert gap["cause"] == link["cause"] == issue["key"]
    assert gap["subjects"] == issue["subjects"] == [f"{prefix}{number}"]
    assert gap["sources"] == issue["sources"] == [post]
    assert link["sources"] == [{"kind": "slide", "id": "05"}, post]
    out.findings.append(issue)
    out.gaps.append(link)
    finding, blocked, pair = to_arrow(out).to_pylist()
    origin = {"kind": "post", "id": str(number), "integer": True}
    assert finding["sources"] == blocked["sources"] == [origin]
    assert pair["sources"] == [{"kind": "slide", "id": "05", "integer": False}, origin]


def test_duplicate_sources_are_per_occurrence_even_after_an_anonymous_row() -> None:
    s = pytest.importorskip("shapely")
    pytest.importorskip("pyarrow")
    posts = Table({"id": [None, 5, "5"], "geometry": [s.Point(0, 0)] * 3}, prefix="P/", crs=crs)
    with (
        closing(open_map(park.schema, recover=True, post=posts)) as on,
        closing(Judge(park.schema, park.rule("post.clear"))) as judge,
    ):
        out = judge.all()
        out.findings = sorted(on.findings, key=lambda f: f["row"])
    first, second = out.findings[1:]
    assert first["sources"] == [{"kind": "post", "id": 5}]
    assert second["sources"] == [{"kind": "post", "id": "5"}]
    [gap] = out.gaps
    assert gap["sources"] == next(f["sources"] for f in out.findings if f["key"] == gap["cause"])
    _, a, b, blocked = to_arrow(out).to_pylist()
    assert (a["row"], b["row"]) == (2, 3)
    assert a["sources"] == [{"kind": "post", "id": "5", "integer": True}]
    assert b["sources"] == [{"kind": "post", "id": "5", "integer": False}]
    assert blocked["sources"] == (a if blocked["cause"] == a["key"] else b)["sources"]


def test_anonymous_source_has_no_invented_id_or_pin() -> None:
    pa = pytest.importorskip("pyarrow")
    posts = Table(pa.table({"id": [7, None], "geometry": [b"bad", b"bad"]}), prefix="P", crs=crs)
    with closing(open_map(park.schema, recover=True, post=posts)) as on:
        out = Outcome()
        out.findings = sorted(on.findings, key=lambda f: f["row"])
    broken, unnamed = out.findings
    assert broken["sources"] == [{"kind": "post", "id": 7}]
    assert unnamed["row"] == 2 and unnamed["sources"] == [None]
    first, second = to_arrow(out, geometry=True).to_pylist()
    assert first["sources"] == [{"kind": "post", "id": "7", "integer": True}]
    assert second["sources"] == [None] and second["row"] == 2
    assert first["geometry"] is second["geometry"] is None


def test_duplicate_id_in_different_tables_uses_the_kind_the_rule_or_link_names() -> None:
    s = pytest.importorskip("shapely")
    pytest.importorskip("pyarrow")
    corner = Table({"id": ["4"]}, prefix="P/")
    post = Table({"id": [4], "geometry": [s.Point(0, 0)]}, prefix="P/", crs=crs)
    slide = Table({"id": [1], "geometry": [s.LineString([(0, 0), (0, 1e-5)])], "posts": [[4]]}, prefix="S/", crs=crs)
    with (
        closing(open_map(park.schema, recover=True, corner=corner, post=post, slide=slide)) as on,
        closing(Judge(park.schema, park.rule("post.clear"))) as clear,
        closing(Judge(park.schema, park.rule("post.near"))) as near,
    ):
        out = clear.all()
        out.add(near.all())
        out.findings = sorted(on.findings, key=lambda f: f["kind"])
    other, target = out.findings
    assert other["sources"] == [{"kind": "corner", "id": "4"}]
    assert target["sources"] == [{"kind": "post", "id": 4}]
    assert len(out.gaps) == 2
    for gap in out.gaps:
        assert gap["cause"] == target["key"]
        assert gap["sources"][-1] == target["sources"][0]
    a, b, owner, link = to_arrow(out).to_pylist()
    assert a["sources"] == [{"kind": "corner", "id": "4", "integer": False}]
    assert b["sources"] == owner["sources"] == [link["sources"][-1]] == [{"kind": "post", "id": "4", "integer": True}]


def test_duplicate_frames_keep_each_links_own_source_and_cause() -> None:
    s = pytest.importorskip("shapely")
    pytest.importorskip("pyarrow")
    posts = Table({"id": [1, 2], "geometry": [s.Point(0, 0)] * 2}, prefix="P:", crs=crs)
    frames = Table(
        {"id": [5, "5"], "geometry": [s.LineString([(0, 0), (0, 1e-5)])] * 2, "posts": [[1], [2, 2]]},
        prefix="S:",
        crs=crs,
    )
    with (
        closing(open_map(park.schema, recover=True, post=posts, slide=frames)) as on,
        closing(Judge(park.schema, park.rule("post.near"))) as judge,
    ):
        out = judge.all()
        causes = {f["row"]: f["key"] for f in on.findings}
    assert len(out.gaps) == 3
    for gap, arrow in zip(out.gaps, to_arrow(out).to_pylist(), strict=True):
        number = int(gap["subjects"][1].removeprefix("P:"))
        assert gap["cause"] == arrow["cause"] == causes[number]
        assert gap["sources"] == [{"kind": "slide", "id": 5 if number == 1 else "5"}, {"kind": "post", "id": number}]
        assert arrow["sources"][0] == {"kind": "slide", "id": "5", "integer": number == 1}
