"""Small things that go wrong between a column and a rule."""

import math
from contextlib import closing
from pathlib import Path
from typing import Any, Literal

import pytest
from loxodrome.ext.tables import Table, open_map
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use, schema_at
from loxodrome.rules.run import Judge, Map, Outcome

s = pytest.importorskip("shapely")
park = Use(Path("tests/park"))
schema = park.schema
line = s.LineString([(120, 4, 3), (120.00001, 4, 0)])
ring = [(0, 0), (0, 0.001), (0.001, 0.001), (0.001, 0)]


def table(g: Any, **options: Any) -> Table:
    return Table({"id": [1], "geometry": [g]}, crs="OGC:CRS84", **options)


def judge(on: Map, name: str) -> Outcome:
    on.use()
    with closing(Judge(schema, park.rule(name))) as j:
        return j.all().sorted()


def test_xy_heights_and_order() -> None:
    for geometry, start, end in [(line, 120000000000, 120000010000), (s.reverse(line), 120000010000, 120000000000)]:
        with closing(open_map(schema, chute=table(geometry, z="m"))) as m:
            [finding] = judge(m, "chute.steep").findings
            assert finding["at"] == {"lat_ndeg": 4000000000, "lon_ndeg": start}
            assert finding["shown"]["to"]["lon_ndeg"] == end
            assert finding["measured"] > 2000


@pytest.mark.parametrize(
    ("kind", "data", "message"),
    [
        ("post", table(s.Point(4, 120)), "latitude"),
        ("post", table(s.Point()), "empty"),
        ("chute", table(s.force_2d(line), z="m"), "Z"),
        ("chute", table(line), "Z"),
        ("chute", table(s.LineString([(1, 2, 1), (1, 2.0001, math.inf)]), z="m"), "height"),
        ("pit", table(s.Polygon(ring, [ring])), "hole"),
        ("pit", table(s.MultiPolygon([s.Polygon(ring)])), "MultiPolygon"),
        ("post", table(s.set_srid(s.Point(1, 2), 3857)), "3857"),
        ("post", Table({"id": [1], "geometry": [s.Point(1, 2)]}), "crs"),
        ("post", Table({"id": [1], "geometry": [s.Point(1, 2)]}, crs="EPSG:4326"), "4326"),
        ("post", Table({"id": [1], "geometry": [s.Point(1, 2)]}, crs="EPSG:3857"), "3857"),
    ],
)
def test_do_not_guess(kind: str, data: Table, message: str) -> None:
    with pytest.raises(SchemaError, match=rf"{kind}\.geometry.*{message}"):
        open_map(schema, **{kind: data})


@pytest.mark.parametrize("heights", [(math.nan, 900), (900, math.nan)])
def test_required_heights_reject_nan(heights: tuple[float, float]) -> None:
    survey = Use(Path("tests/survey")).schema
    data = table(s.LineString([(0, 0, heights[0]), (0.00002, 0, heights[1])]), z="mm")
    with pytest.raises(SchemaError, match="chute.geometry row 0.*height"):
        open_map(survey, chute=data)
    with closing(open_map(survey, chute=data, recover=True)) as on:
        [problem] = on.findings
        assert problem["rule"] == "schema.height" and problem["found"] == 1


@pytest.mark.parametrize("coords", [[], [(0, 0, math.nan)]])
def test_short_lines_are_not_drawings(coords: list[tuple[float, ...]]) -> None:
    data = table(coords, z="mm")
    with pytest.raises(SchemaError, match="row 0"):
        open_map(schema, chute=data)
    with closing(open_map(schema, chute=data, recover=True)) as on:
        assert [f["rule"] for f in on.findings] == ["schema.geometry"]


@pytest.mark.parametrize("z", [True, False, 2000.5, 2000.0000001, math.nextafter(2000.0, 0.0)])
def test_bad_height_keeps_the_plan_in_recovery(z: float) -> None:
    data = table([(0.0, 0.0, 0), (0.00002, 0, z)], z="mm")
    with pytest.raises(SchemaError, match="row 0.*whole millimetres.*round"):
        open_map(schema, chute=data)
    with closing(open_map(schema, chute=data, recover=True)) as on:
        [problem] = on.findings
        assert problem["rule"] == "schema.height" and problem["found"] == 1
        assert problem["at"] == {"lon_ndeg": 20000, "lat_ndeg": 0}
        assert problem["detail"] == "vertex 1 has an invalid height in mm"


@pytest.mark.parametrize("unit,valid,um", [("m", 2000.0, 2000000), ("um", 1.001, 1001)])
def test_heights_follow_the_survey_unit(
    unit: str, valid: float, um: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = Path("tests/survey/schema.toml").read_text().replace('unit = "mm"', f'unit = "{unit}"')
    monkeypatch.chdir(tmp_path)
    folder = Path(f"survey_{unit}")
    folder.mkdir()
    (folder / "schema.toml").write_text(text)
    survey = schema_at(folder)
    for recover in (False, True):
        data = table([(0, 0, valid), (0.00002, 0, -valid)], z="mm")
        with closing(open_map(survey, chute=data, recover=recover)) as on:
            assert not on.findings
            view = core.geometry_of(0, survey.module.Chute.descent.number, 1)
            assert [core.geometry_height(view, core.place_on(0, i)) for i in (0, 1)] == [um, -um]
    if unit == "m":
        bad = table([(0, 0, 1500), (0.00002, 0, 0)], z="mm")
        with pytest.raises(SchemaError, match="whole metres"):
            open_map(survey, chute=bad)
        with closing(open_map(survey, chute=bad, recover=True)) as on:
            [problem] = on.findings
            assert problem["rule"] == "schema.height"


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_masked_coordinate_does_not_reveal_its_value(axis: int) -> None:
    np = pytest.importorskip("numpy")
    coords = np.ma.array([(0, 0, 900), (0.00002, 0, 0)])
    coords[1, axis] = np.ma.masked
    data = table(coords, z="mm")
    with pytest.raises(SchemaError, match="row 0.*missing geometry or coordinate"):
        open_map(schema, chute=data)
    with closing(open_map(schema, chute=data, recover=True)) as on:
        assert [f["rule"] for f in on.findings] == ["schema.geometry"]


@pytest.mark.parametrize("shape", [s.LineString, list])
def test_do_not_invent_or_drop_z(shape: Any) -> None:
    xy = table(shape([(0, 0), (0.00002, 0)]), z="mm")
    xyz = table(shape([(0, 0, math.nan), (0.00002, 0, 900)]))
    for data in (xy, xyz):
        with pytest.raises(SchemaError, match="row 0.*Z"):
            open_map(schema, chute=data)
        with closing(open_map(schema, chute=data, recover=True)) as on:
            assert on.findings


@pytest.mark.parametrize("recover", [False, True])
def test_point_and_closed_ring_coordinates(recover: bool) -> None:
    with closing(
        open_map(
            schema,
            post=table((1, 2)),
            pit=Table({"id": [2], "geometry": [[*ring, ring[0]]]}, crs="OGC:CRS84"),
            recover=recover,
        )
    ) as on:
        assert not on.findings
        assert sorted(core.position_count(i) for i in range(2)) == [1, 4]


def test_do_not_flatten_a_polygon_with_a_missing_first_height() -> None:
    shell = [(*p, z) for p, z in zip(ring, [math.nan, 1, 2, 3])]
    for shape in (s.Polygon(shell), [*shell, shell[0]]):
        with pytest.raises(SchemaError, match="row 0.*Z"):
            open_map(schema, pit=table(shape))


def test_null_empty_absent_and_zero() -> None:
    data: dict[str, Any] = {"id": [1, 2], "geometry": [s.Polygon(ring)] * 2, "depth_mm": [0, None]}
    with pytest.raises(SchemaError, match="pit.depth_mm.*row 1.*null"):
        open_map(schema, pit=Table(data, crs="OGC:CRS84"))
    depth = schema.module.Pit.depth.number
    policy: Literal["unknown", "none"]
    for policy in ("unknown", "none"):
        with closing(open_map(schema, pit=Table(data, crs="OGC:CRS84", nulls={"depth_mm": policy}))):
            assert core.number_of(0, depth) == 0
            n = core.number_of(1, depth)
            assert math.isnan(n) if policy == "unknown" else n == math.inf
            assert core.position_count(0) == 4
    del data["depth_mm"]
    with closing(open_map(schema, pit=Table(data, crs="OGC:CRS84"))):
        assert math.isnan(core.number_of(1, depth))


def test_integer_ids_links_large_strings_and_chunks() -> None:
    pa = pytest.importorskip("pyarrow")
    big = 2**63 + 3
    group = pa.chunked_array(
        [pa.array([value], type=pa.large_string()).dictionary_encode() for value in ["all", "toddlers"]]
    )
    posts = pa.table(
        {"id": pa.array([big, 2], type=pa.uint64()), "age_group": group, "geometry": [s.Point(120, 4).wkb] * 2}
    )
    nets = pa.table(
        {
            "id": ["N", "M"],
            "posts": pa.array([[2, big], []], type=pa.large_list(pa.uint64())),
            "geometry": [s.force_2d(line).wkb] * 2,
        }
    )
    with closing(open_map(schema, post=Table(posts, crs="OGC:CRS84"), net=Table(nets, crs="OGC:CRS84"))):
        n = schema.module.Net.posts.number
        assert [core.id_of(core.link_at(0, n, k)) for k in (0, 1)] == ["2", str(big)]
        assert core.link_count(1, n) == 0
        assert core.text(core.text_of(core.link_at(0, n, 0), schema.module.Post.age_group.number)) == "toddlers"


def test_units_agree_even_if_the_column_is_empty() -> None:
    pa = pytest.importorskip("pyarrow")
    data = pa.table({"id": [1], "geometry": [s.Polygon(ring).wkb], "depth": [2.5]})

    def with_unit(name: str) -> Table:
        return Table(data.set_column(2, pa.field(name, pa.float64(), metadata={"unit": "m"}), data[2]), crs="OGC:CRS84")

    with closing(open_map(schema, pit=with_unit("depth"))):
        assert core.number_of(0, schema.module.Pit.depth.number) == 2500000
    with pytest.raises(SchemaError, match="depth_mm.*unit"):
        open_map(schema, pit=with_unit("depth_mm"))
    with pytest.raises(SchemaError, match="depth.*unit"):
        open_map(schema, pit=Table(data.slice(0, 0), crs="OGC:CRS84"))


def test_findings_gaps_and_missing_columns(tmp_path: Path) -> None:
    pq = pytest.importorskip("pyarrow.parquet")
    from loxodrome.ext.tables import to_arrow

    with closing(open_map(schema, chute=table(line, z="m"))) as m:
        out = judge(m, "chute.steep")
    with closing(open_map(schema, chute=table(s.force_2d(line)))) as m:
        out.add(judge(m, "chute.steep"))
    out.not_in_data[("other", "pit.depth")] = 3
    assert to_arrow(out).schema == to_arrow(Outcome()).schema
    assert "geometry" not in to_arrow(out).column_names
    result = to_arrow(out, geometry=True)
    assert result.schema == to_arrow(Outcome(), geometry=True).schema
    path = tmp_path / "report.parquet"
    pq.write_table(result, path)
    saved = pq.read_table(path)
    assert b"geo" in saved.schema.metadata
    finding, gap, count = result.to_pylist()
    assert finding["shown"] == [dict(name="to", **out.findings[0]["shown"]["to"])]
    assert finding["subjects"] == ["1"]
    assert s.from_wkb(finding["geometry"]) == s.Point(120, 4)
    assert gap["geometry"] is None and gap["reason"] == "missing_height"
    assert saved.column("key").to_pylist() == ["chute.steep/1", "chute.steep/1", None]
    assert saved.column("subjects").to_pylist() == [["1"], ["1"], None]
    assert "subject" not in saved.column_names
    assert count["count"] == 3 and count["about"] == "pit.depth" and count["geometry"] is None


def test_a_null_list_and_a_list_of_no_ids() -> None:
    pa = pytest.importorskip("pyarrow")
    data = pa.table({"id": [1, 2], "kinds": [None, []]})
    links = schema.module.Property.kinds.number
    with pytest.raises(SchemaError, match="property.kinds row 0.*null"):
        open_map(schema, property=data)
    with closing(open_map(schema, property=Table(data, nulls={"kinds": "unknown"}))):
        assert [core.link_count(i, links) for i in range(2)] == [-1, 0]
    with closing(open_map(schema, property=Table(data, nulls={"kinds": "none"}))):
        assert [core.link_count(i, links) for i in range(2)] == [0, 0]


def test_omitted_and_empty_tables_control_reverse_links() -> None:
    post = table(s.Point(1, 2))
    with closing(open_map(schema, post=post)) as on:
        [gap] = judge(on, "post.load").gaps
        assert gap["reason"] == "missing_table"
    empty = Table({"id": [], "geometry": []}, crs="OGC:CRS84")
    with closing(open_map(schema, post=post, net=empty, slide=empty)) as on:
        assert judge(on, "post.load").gaps == []


@pytest.mark.parametrize("recover", [False, True])
def test_unsupplied_destination_in_column_input(recover: bool) -> None:
    slides = Table({"id": [1], "geometry": [s.force_2d(line)], "posts": [[2]]}, prefix="S/", crs="OGC:CRS84")
    with closing(open_map(schema, slide=slides, recover=recover)) as on:
        assert not on.findings
        [gap] = judge(on, "post.near").gaps
        assert (gap["reason"], gap["about"]) == ("missing_table", "post")


def test_names_and_units_are_checked_before_any_numbers_are_seen() -> None:
    pa = pytest.importorskip("pyarrow")
    data = pa.table({"id": [1], "geometry": [s.force_2d(line).wkb], "tested_with_g": [0]})
    with pytest.raises(SchemaError, match="tested_g.*unknown"):
        open_map(schema, net=Table(data.rename_columns(["id", "geometry", "tested_g"]), crs="OGC:CRS84"))
    with closing(open_map(schema, net=Table(data, crs="OGC:CRS84"))):
        assert core.number_of(0, schema.module.Net.tested_with.number) == 0
    with pytest.raises(SchemaError, match="tested_with_kg.*already"):
        open_map(schema, net=Table(data.append_column("tested_with_kg", pa.array([1])), crs="OGC:CRS84"))
    with pytest.raises(SchemaError, match="tested_with_g.*unit"):
        open_map(schema, net=Table(data, crs="OGC:CRS84", units={"tested_with_g": "kg"}))


def test_source_ids_on_both_ends_after_closing_the_table_map() -> None:
    from loxodrome.ext.tables import to_arrow

    pa = pytest.importorskip("pyarrow")
    posts = Table({"code": [5], "geometry": [s.Point(0, 0)]}, id="code", crs="OGC:CRS84", prefix="P/")
    slides = Table(
        pa.table(
            {
                "id": ["5", "05"],
                "geometry": [s.LineString([(0, y), (0.001, y)]).wkb for y in (0.00001, 0.000003)],
                "posts": [[5], [5]],
            }
        ),
        crs="OGC:CRS84",
        prefix="S@",
    )
    empty = Table({"id": [], "geometry": []}, crs="OGC:CRS84")
    with closing(open_map(schema, post=posts, slide=slides, net=empty)) as on:
        out = judge(on, "post.near")
        [finding] = out.findings
        [gap] = out.gaps
        assert finding["subjects"] == ["S@5", "P/5"]
        assert finding["key"] == "post.near/S%405/P%2F5"
        assert finding["sources"] == [{"kind": "slide", "id": "5"}, {"kind": "post", "id": 5}]
        assert gap["sources"] == [{"kind": "slide", "id": "05"}, {"kind": "post", "id": 5}]
        on.change(
            {
                "crs": "OGC:CRS84",
                "slide": [
                    dict(id=id, geometry=[[0, 0], [1000, 0]], posts=["P/5"], age_group=None) for id in ("S@5", "S@05")
                ],
            }
        )
        [load] = judge(on, "post.load").findings
        assert load["sources"][0] == {"kind": "post", "id": 5}
        assert sorted(it["id"] for it in load["sources"][1:]) == ["05", "5"]
    answer, unknown = to_arrow(out).to_pylist()
    assert answer["sources"] == [
        {"kind": "slide", "id": "5", "integer": False},
        {"kind": "post", "id": "5", "integer": True},
    ]
    assert unknown["sources"][0]["id"] == "05"
    assert finding["sources"][1]["id"] == 5


@pytest.mark.parametrize("recover", [False, True])
def test_prefixed_crossings_keep_their_place_and_both_source_ids(recover: bool) -> None:
    from tests.test_say_more import EXCEPTION, PREFIX, prefixed

    rows = prefixed()
    known = rows["chute"][:2]
    table = Table(
        {
            "id": ["C", "B"],
            "is_wet": [True, False],
            "corner": [None, None],
            "geometry": [s.LineString([(x / 1e9, y / 1e9, z) for x, y, z in row["geometry"]]) for row in known],
        },
        crs="OGC:CRS84",
        z="mm",
        prefix=PREFIX,
        nulls={"corner": "none"},
    )
    with (
        closing(open_map(schema, chute=table, recover=recover)) as on,
        closing(Judge(schema, park.rule("chute.crossings"), EXCEPTION)) as rule,
    ):
        # The third chute is an unsurveyed row added after the XYZ table.
        on.change({"crs": "OGC:CRS84", "chute": rows["chute"][2:]})
        actual = rule.all().sorted()
    with closing(Map.of_rows(schema, rows)), closing(Judge(schema, park.rule("chute.crossings"), EXCEPTION)) as rule:
        # Pieces receive the resolved ids of this same snapshot.
        expected = rule.all().sorted()
    assert len(actual.findings) == 2
    for finding in actual.findings:
        assert finding.pop("sources") == [{"kind": "chute", "id": "C"}, {"kind": "chute", "id": "B"}]
    assert actual.findings == expected.findings
    assert [g["key"] for g in actual.gaps] == [g["key"] for g in expected.gaps]


@pytest.mark.parametrize("recover", [False, True])
def test_a_table_map_can_give_a_window_in_nanodegrees(recover: bool) -> None:
    empty = Table({"id": [], "geometry": []}, crs="OGC:CRS84")
    shell = [(-100000, -100000), (100000, -100000), (100000, 100000), (-100000, 100000)]
    posts = Table({"id": ["P", "I"], "geometry": [s.Point(0.000099, 0), s.Point(0, 0)]}, crs="OGC:CRS84")
    tables = {"post": posts, "net": empty, "slide": empty}
    if recover:
        # An unrelated bad row should survive as a finding in the same snapshot.
        tables["pit"] = table(s.Point(0, 0))
    with closing(
        open_map(schema, recover=recover, covers={"shell": shell, "incoming_m": {"frame.posts": 3}}, **tables)
    ) as on:
        assert bool(on.findings) == recover
        with closing(Judge(schema, park.rule("post.load"))) as rule:
            out = rule.all(record_passes=True)
        assert out.passed == ["post.load/I"]
        assert [(gap["key"], gap["reason"]) for gap in out.gaps] == [("post.load/P", "outside_coverage")]
        [gap] = judge(on, "post.clear").gaps
        assert (gap["reason"], gap["about"]) == ("outside_coverage", "post")


@pytest.mark.parametrize("recover", [False, True])
def test_a_prefixed_target_may_lie_beyond_its_table_window(recover: bool) -> None:
    posts = Table({"id": [1], "geometry": [s.Point(0, 0)]}, prefix="P/", crs="OGC:CRS84")
    slides = Table(
        {"id": [1], "geometry": [s.LineString([(0, 0), (0.00001, 0)])], "posts": [[1, 2]]},
        prefix="S@",
        crs="OGC:CRS84",
    )
    shell = [(-5000, -5000), (5000, -5000), (5000, 5000), (-5000, 5000)]
    with (
        closing(open_map(schema, post=posts, slide=slides, recover=recover, covers={"shell": shell})) as on,
        closing(Judge(schema, park.rule("post.near"))) as near,
    ):
        assert not on.findings
        out = near.all(record_passes=True)
        assert out.passed == ["post.near/S%401/P%2F1"]
        [gap] = out.gaps
        assert (gap["key"], gap["reason"], gap["about"]) == ("post.near/S%401/P%2F2", "outside_coverage", "post")
        assert gap["sources"] == [{"kind": "slide", "id": 1}, None]
        on.change({"crs": "OGC:CRS84", "covers": None})
        [issue] = on.findings
        assert issue["key"] == near.all().gaps[0]["cause"] == "schema.missing_target/S%401@posts"


@pytest.mark.parametrize("storage", ["python", "arrow", "numpy"])
@pytest.mark.parametrize("recover", [False, True])
def test_whole_float_columns(storage: str, recover: bool) -> None:
    playground = Use(Path("example/playground")).schema
    seats = playground.module.Swing.seats.number
    line2 = s.LineString([(0, 0), (0.00001, 0)])

    def swings(count: float, key: Any = 1) -> Table:
        data: dict[str, Any] = {"id": [key], "geometry": [line2], "seats": [count]}
        if storage == "arrow":
            data["geometry"] = [line2.wkb]
            return Table(pytest.importorskip("pyarrow").table(data), crs="OGC:CRS84")
        if storage == "numpy":
            data["seats"] = pytest.importorskip("numpy").array([count])
        return Table(data, crs="OGC:CRS84")

    for n in (-2.0, -0.0, float(2**53 - 1)):
        with closing(open_map(playground, swing=swings(n), recover=recover)) as on:
            on.use()
            assert not on.findings
            assert core.number_of(0, seats) == n
    for bad in (2.5, math.nextafter(2.0, 3.0), float(2**53), -float(2**53), math.inf, math.nan):
        if recover:
            with closing(open_map(playground, swing=swings(bad), recover=True)) as on:
                assert [p["rule"] for p in on.findings] == ["schema.invalid_number"]
        else:
            with pytest.raises(SchemaError, match="seats"):
                open_map(playground, swing=swings(bad))
    if not recover:
        with pytest.raises(SchemaError, match="id"):
            open_map(playground, swing=swings(2.0, 1.0))
