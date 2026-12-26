"""Small things that go wrong between a column and a rule."""

import math
from contextlib import closing
from pathlib import Path
from typing import Any, Literal

import pytest
from loxodrome.ext.tables import Table, open_map
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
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
        ("chute", table(s.LineString([(1, 2, 1), (1, 2.0001, math.nan)]), z="m"), "height"),
        ("pit", table(s.Polygon(ring, [ring])), "hole"),
        ("pit", table(s.MultiPolygon([s.Polygon(ring)])), "MultiPolygon"),
        ("post", table(s.set_srid(s.Point(1, 2), 3857)), "3857"),
        ("post", Table({"id": [1], "geometry": [s.Point(1, 2)]}), "crs"),
        ("post", Table({"id": [1], "geometry": [s.Point(1, 2)]}, crs="EPSG:3857"), "3857"),
    ],
)
def test_do_not_guess(kind: str, data: Table, message: str) -> None:
    with pytest.raises(SchemaError, match=rf"{kind}\.geometry.*{message}"):
        open_map(schema, **{kind: data})


def test_null_empty_absent_and_zero() -> None:
    data: dict[str, Any] = {"id": [1, 2], "geometry": [s.Polygon(ring)] * 2, "depth_mm": [0, None]}
    with pytest.raises(SchemaError, match="pit.depth_mm.*row 1.*null"):
        open_map(schema, pit=Table(data, crs="EPSG:4326"))
    depth = schema.module.Pit.depth.number
    policy: Literal["unknown", "none"]
    for policy in ("unknown", "none"):
        with closing(open_map(schema, pit=Table(data, crs="EPSG:4326", nulls={"depth_mm": policy}))):
            assert core.number_of(0, depth) == 0
            n = core.number_of(1, depth)
            assert math.isnan(n) if policy == "unknown" else n == math.inf
            assert core.position_count(0) == 4
    del data["depth_mm"]
    with closing(open_map(schema, pit=Table(data, crs="EPSG:4326"))):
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
            "geometry": [line.wkb] * 2,
        }
    )
    with closing(open_map(schema, post=Table(posts, crs="EPSG:4326"), net=Table(nets, z="m", crs="EPSG:4326"))):
        n = schema.module.Net.posts.number
        assert [core.id_of(core.link_at(0, n, k)) for k in (0, 1)] == ["2", str(big)]
        assert core.link_count(1, n) == 0
        assert core.text(core.text_of(core.link_at(0, n, 0), schema.module.Post.age_group.number)) == "toddlers"


def test_units_agree_even_if_the_column_is_empty() -> None:
    pa = pytest.importorskip("pyarrow")
    data = pa.table({"id": [1], "geometry": [s.Polygon(ring).wkb], "depth": [2.5]})

    def with_unit(name: str) -> Table:
        return Table(data.set_column(2, pa.field(name, pa.float64(), metadata={"unit": "m"}), data[2]), crs="EPSG:4326")

    with closing(open_map(schema, pit=with_unit("depth"))):
        assert core.number_of(0, schema.module.Pit.depth.number) == 2500000
    with pytest.raises(SchemaError, match="depth_mm.*unit"):
        open_map(schema, pit=with_unit("depth_mm"))
    with pytest.raises(SchemaError, match="depth.*unit"):
        open_map(schema, pit=Table(data.slice(0, 0), crs="EPSG:4326"))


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
        assert gap["reason"] == "missing_link"
    empty = Table({"id": [], "geometry": []}, crs=4326)
    with closing(open_map(schema, post=post, net=empty, slide=empty)) as on:
        assert judge(on, "post.load").gaps == []


def test_names_and_units_are_checked_before_any_numbers_are_seen() -> None:
    pa = pytest.importorskip("pyarrow")
    data = pa.table({"id": [1], "geometry": [line.wkb], "tested_g": [0]})
    with closing(open_map(schema, net=Table(data, crs=4326, z="m"))):
        assert core.number_of(0, schema.module.Net.tested_with.number) == 0
    with pytest.raises(SchemaError, match="tested_with_kg.*already"):
        open_map(schema, net=Table(data.append_column("tested_with_kg", pa.array([1])), crs=4326, z="m"))
    with pytest.raises(SchemaError, match="tested_g.*unit"):
        open_map(schema, net=Table(data, crs=4326, z="m", units={"tested_g": "kg"}))


@pytest.mark.parametrize("z,scale", [("m", 1_000_000), ("mm", 1000), ("um", 1)])
def test_height_round_trip_and_row_edit(z: Any, scale: int) -> None:
    values = [-11_000_000_001, -501, 0, 500, 501, 1_000_001, 12_345_600, 8_848_860_000]
    shape = s.LineString([(0.00001 * i, 0, h / scale) for i, h in enumerate(values)])
    with closing(open_map(schema, chute=table(shape, z=z))) as on:
        assert [core.place_height(core.place_on(0, i)) for i in range(len(values))] == values
        on.change({"chute": [{"id": "1", "at": [[0, 0], [0, 1]], "heights_um": [-501, 500]}]})
        assert core.place_height(core.place_on(0, 0)) == -501
        on.change({"chute": [{"id": "1", "at": [[0, 0], [0, 1]], "heights_mm": [-1, 0]}]})
        assert core.place_height(core.place_on(0, 0)) == -1000


@pytest.mark.parametrize(
    "bad", [0.0000005, -0.0000001, math.nextafter(1.0, 0), math.inf, 2147483.647001, -2147483.648001]
)
def test_off_grid_height_is_located(bad: float) -> None:
    wrong = s.LineString([(0, 0, 1), (0, 0.0001, bad)])
    with pytest.raises(SchemaError, match="chute.path row 1.*vertex 1.*height"):
        open_map(schema, chute=Table({"id": [1, 2], "path": [line, wrong]}, geometry="path", crs=4326, z="m"))
