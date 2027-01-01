"""The column loader must give the row engine the same map, including unknown cells."""

import json
import math
import random
import struct
import subprocess
import sys
from collections.abc import Generator, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal, override

import pytest
from loxodrome.ext.tables import Table, _read, open_map
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use, schema_at
from loxodrome.rules.run import Judge, Map

park = Use(Path("tests/park"))
schema = park.schema


def test_imports_are_optional() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
import loxodrome.rules
import loxodrome.ext.tables
assert not {'shapely','pyarrow','pyproj','geopandas','polars'} & sys.modules.keys()
""",
        ],
        check=True,
    )


def test_column_load_and_row_edit(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_rows(*args: Any) -> None:
        pytest.fail("the column loader called edit")

    with monkeypatch.context() as patch:
        patch.setattr(core, "edit", no_rows)
        on = open_map(
            schema,
            property=Table(
                {
                    "id": [1, 2, 3],
                    "fields": [None, "ok", None],
                    "number": [None, None, "self"],
                    "kinds": [[3, 2], None, []],
                },
                nulls={"fields": "none", "number": "unknown", "kinds": "unknown"},
            ),
        )
    with closing(on):
        prop = schema.module.Property
        assert core.text_of(0, prop.fields.number) == -2
        assert core.text_of(0, prop.number.number) == -1
        assert core.text(core.text_of(1, prop.fields.number)) == "ok"
        assert core.link_count(1, prop.kinds.number) == -1
        assert core.link_count(2, prop.kinds.number) == 0
        assert [core.link_at(0, prop.kinds.number, i) for i in (0, 1)] == [2, 1]
        with pytest.raises(ValueError, match="fresh"):
            core.load_tables([])
        on.change({"crs": "OGC:CRS84", "property": [{"id": "1", "kinds": []}]})
        assert core.link_count(0, prop.kinds.number) == 0
        assert core.text_of(0, prop.fields.number) == -1


def test_one_id_across_batches_of_a_load() -> None:
    pytest.importorskip("numpy")
    line = [[(0, 0), (0.00001, 0)]]
    batches = [
        _read(
            schema,
            schema.module.Net,
            Table({"id": ["N"], "geometry": line, "tested_with_kg": [kg]}, crs="OGC:CRS84"),
            {},
            None,
        )
        for kg in (10, 250)
    ]
    with closing(Map(schema)), pytest.raises(ValueError, match="N appears twice"):
        core.load_tables(batches)


def test_forward_links_and_later_edits_are_not_duplicate_rows() -> None:
    def corner(key: str, target: str) -> object:
        return _read(schema, schema.module.Corner, Table({"id": [key], "part_of": [target]}), {}, None)

    with closing(Map(schema)) as on:
        core.load_tables([corner("A", "B"), corner("B", "A")])
        assert not on.findings
        on.change({"crs": "OGC:CRS84", "corner": [{"id": "A", "part_of": "C"}, {"id": "C"}]})
        assert core.id_of(core.link_at(0, schema.module.Corner.part_of.number, 0)) == "C"


@pytest.mark.parametrize("recover", [False, True])
def test_repeated_unit_in_a_mapping(recover: bool) -> None:
    pytest.importorskip("numpy")

    class Units(dict[str, str]):
        @override
        def items(self) -> Any:
            return [("tested_with", "kg"), ("tested_with", "g")]

    data = {"id": ["N"], "geometry": [[(0, 0), (0.00001, 0)]], "tested_with": [250]}
    with pytest.raises(SchemaError, match="tested_with.*once"):
        open_map(schema, net=Table(data, crs="OGC:CRS84", units=Units(tested_with="kg")), recover=recover)


@pytest.mark.parametrize("accessor", ["getlist", "getall"])
@pytest.mark.parametrize("column", [False, True])
def test_items_can_hide_a_second_unit_or_column(accessor: str, column: bool) -> None:
    pytest.importorskip("numpy")

    class First(dict[str, Any]):
        pass

    data = First(id=["N"], geometry=[[(0, 0), (0.00001, 0)]], tested_with=[250])
    units = First(tested_with="kg")
    more = [10] if column else "g"

    def values(key: str) -> list[Any]:
        source = data if column else units
        return [source[key], more] if key == "tested_with" else [source[key]]

    setattr(data if column else units, accessor, values)
    with pytest.raises(SchemaError, match="tested_with.*once"):
        open_map(schema, net=Table(data, crs="OGC:CRS84", units=units))


def test_one_id_across_arrow_batches() -> None:
    pa = pytest.importorskip("pyarrow")
    line = struct.pack(">BII4d", 0, 2, 2, 0, 0, 0.00001, 0)
    batches = [pa.record_batch({"id": ["N"], "geometry": [line], "tested_with_kg": [kg]}) for kg in (10, 250)]
    reader = pa.RecordBatchReader.from_batches(batches[0].schema, batches)
    with _unchanged_map(), pytest.raises(SchemaError, match="N appears twice"):
        open_map(schema, corner={"id": ["C"]}, net=Table(reader, crs="OGC:CRS84"))


def test_arrow_forward_links_and_later_edits_are_not_duplicate_rows() -> None:
    pa = pytest.importorskip("pyarrow")
    batches = [pa.record_batch({"id": [key], "part_of": [target]}) for key, target in [("A", "B"), ("B", "A")]]
    reader = pa.RecordBatchReader.from_batches(batches[0].schema, batches)
    with closing(open_map(schema, corner=reader)) as on:
        assert not on.findings
        on.change({"crs": "OGC:CRS84", "corner": [{"id": "A", "part_of": "C"}, {"id": "C"}]})
        assert core.id_of(core.link_at(0, schema.module.Corner.part_of.number, 0)) == "C"


def test_invalid_rows_never_reach_judgement() -> None:
    s = pytest.importorskip("shapely")
    with pytest.raises(SchemaError, match="post.id row 0.*twice"):
        open_map(schema, corner={"id": ["2"]}, post=Table({"id": [2], "geometry": [s.Point(0, 0)]}, crs="OGC:CRS84"))
    with pytest.raises(SchemaError, match="slide.posts row 1.*corner.*existing post"):
        open_map(
            schema,
            corner={"id": ["2"]},
            slide=Table(
                {"id": [3, 4], "geometry": [s.LineString([(0, 0), (0, 0.001)])] * 2, "posts": [[], [2]]},
                crs="OGC:CRS84",
            ),
        )
    # Strict import can only reject a missing id if the table was supplied.
    slides = Table(
        {"id": ["S"], "geometry": [s.LineString([(0, 0), (0, 0.001)])], "posts": [["missing"]]}, crs="OGC:CRS84"
    )
    with closing(open_map(schema, slide=slides)) as on, closing(Judge(schema, park.rule("post.near"))) as judge:
        assert not on.findings
        [gap] = judge.all().gaps
        assert (gap["reason"], gap["about"]) == ("missing_table", "post")
    with pytest.raises(SchemaError, match="slide.posts row 0.*missing"):
        open_map(schema, slide=slides, post=Table({"id": [], "geometry": []}, crs="OGC:CRS84"))
    with pytest.raises(SchemaError, match="chute.path row 0.*20000"):
        open_map(
            schema,
            chute=Table({"id": ["A"], "path": [s.LineString([(0, 0), (0, 1)])]}, crs="OGC:CRS84", geometry="path"),
        )


def _report(on: Map) -> list[Any]:
    with closing(on):
        assert not on.findings
        answer = []
        for name in ("chute.steep", "chute.ends", "pit.size", "post.near", "post.clear", "post.load", "net.tested"):
            with closing(Judge(schema, park.rule(name))) as j:
                out = j.all().sorted()
                for item in out.findings + out.gaps:
                    if "sources" in item:
                        sources = item.pop("sources")
                        assert [one["id"] for one in sources] == item["subjects"]
                        assert all(one["kind"] for one in sources)
                answer.append(vars(out))
        return answer


@pytest.mark.parametrize("encoding", ["coordinates", "shapely", "wkb", "ewkb", "separated", "interleaved", "geopandas"])
@pytest.mark.parametrize(
    "heights",
    [
        [[None, 900], [900, None], [None, 0, None, -10, None], [-(2**31), None, 2**31 - 1]],
        [[None, None]],
    ],
)
def test_unmeasured_vertices_match_rows(encoding: str, heights: list[list[int | None]]) -> None:
    pytest.importorskip("numpy")
    rows: list[dict[str, Any]] = [
        {"id": str(i), "geometry": [[j * 20000, 0, z] for j, z in enumerate(line)]} for i, line in enumerate(heights)
    ]
    lines = [[(x / 1e9, y / 1e9, math.nan if z is None else z) for x, y, z in row["geometry"]] for row in rows]
    ids = [row["id"] for row in rows]
    data: Any
    if encoding == "coordinates":
        data = {"id": ids, "geometry": lines}
    elif encoding in ("shapely", "geopandas"):
        s = pytest.importorskip("shapely")
        data = {"id": ids, "geometry": [s.LineString(line) for line in lines]}
        ambiguous = heights == [[None, None]] and s.get_coordinate_dimension(data["geometry"][0]) == 2
        if encoding == "geopandas":
            gp = pytest.importorskip("geopandas")
            data = gp.GeoDataFrame(data, geometry="geometry", crs="OGC:CRS84")
        if ambiguous:
            table = Table(data, crs="OGC:CRS84", z="mm")
            with pytest.raises(SchemaError, match="row 0.*cannot tell.*XY.*unknown.*rows.*coordinates"):
                open_map(schema, chute=table)
            with closing(open_map(schema, chute=table, recover=True)) as on:
                assert [f["rule"] for f in on.findings] == ["schema.height"]
            return
    elif encoding in ("wkb", "ewkb"):
        pa = pytest.importorskip("pyarrow")
        code = 1002 if encoding == "wkb" else 0x80000002
        shapes = [
            struct.pack(">BII", 0, code, len(line)) + b"".join(struct.pack(">3d", *p) for p in line) for line in lines
        ]
        data = pa.table({"id": ids, "geometry": shapes})
    else:
        pa = pytest.importorskip("pyarrow")
        from tests.test_table_formats import _native

        xyz = (
            pa.struct([(k, pa.float64()) for k in "xyz"])
            if encoding == "separated"
            else pa.list_(pa.field("xyz", pa.float64()), 3)
        )
        data = _native("linestring", pa.array(lines, type=pa.list_(xyz))).set_column(0, "id", pa.array(ids))

    def snapshot(on: Map) -> list[Any]:
        for i, line in enumerate(heights):
            view = core.geometry_of(i, schema.module.Chute.geometry.number, 2)
            assert core.position_count(i) == len(line)
            for j, z in enumerate(line):
                p = core.geometry_vertex(view, j)
                assert (core.place_lon_ndeg(p), core.place_lat_ndeg(p)) == (j * 20000, 0)
                assert core.knows_height(view, p) == (z is not None)
                height = core.vertex_height(p, 2)
                assert math.isnan(height) if z is None else height == z * 1000
        return _report(on)

    expected = snapshot(Map.of_rows(schema, {"crs": "OGC:CRS84", "chute": rows}))
    assert [g["reason"] for g in expected[0]["gaps"]] == ["missing_height"] * len(rows)
    table = Table(data, crs="OGC:CRS84", z="mm")
    for recover in (False, True):
        assert snapshot(open_map(schema, chute=table, recover=recover)) == expected


@pytest.mark.parametrize(("lat", "lon"), [(4, 120), (0, 179.99999), (89.9999, -179.99999), (-89.9999, 0)])
def test_random_maps(lat: float, lon: float) -> None:
    s = pytest.importorskip("shapely")
    pa = pytest.importorskip("pyarrow")
    rng = random.Random(731)

    def position(dy: int, dx: int) -> list[int]:
        return [(round(lon * 1e9) + dx + 180_000_000_000) % 360_000_000_000 - 180_000_000_000, round(lat * 1e9) + dy]

    for _ in range(10):
        rows: dict[str, Any] = {"post": [], "chute": [], "pit": [], "net": []}
        for i in range(4):
            way = [position(rng.randint(-20000, 20000), x) for x in [-30000, 0, 30000]]
            if rng.randrange(2):
                way.reverse()
            rows["post"].append(dict(id=f"P{i}", geometry=way[0], age_group=rng.choice(["toddlers", None, "all"])))
            rows["chute"].append(
                dict(
                    id=f"C{i}",
                    geometry=[[*p, rng.randint(-500, 3000)] for p in way],
                    is_wet=bool(i % 2),
                    into=f"A{i}",
                )
            )
            pit = [position(y, x) for y, x in [(-40000, -40000), (-40000, 40000), (40000, 40000), (40000, -40000)]]
            rows["pit"].append(dict(id=f"A{i}", geometry={"shell": pit}, depth=rng.choice([None, 0, 1.25])))
            rows["net"].append(
                dict(
                    id=f"N{i}",
                    geometry=way,
                    posts=[f"P{rng.randrange(4)}" for j in range(i)],
                    corner=None,
                    age_group="all",
                    tested_with=rng.randint(0, 300),
                )
            )
        units = {"net": {"tested_with": "kg"}, "pit": {"depth": "m"}}
        reference = _report(Map.of_rows(schema, dict(rows, crs="OGC:CRS84", units=units)))
        assert any(r["findings"] for r in reference)
        for arrow in [False, True]:
            tables = {}
            for name, items in rows.items():
                data = {key: [row[key] for row in items] for key in items[0] if key != "geometry"}
                shapes = []
                for row in items:
                    plan = row["geometry"]
                    points = [plan] if name == "post" else plan["shell"] if name == "pit" else plan
                    coords = [(x / 1e9, y / 1e9, *(h / 1000 for h in z)) for x, y, *z in points]
                    make = {"post": s.Point, "chute": s.LineString, "pit": s.Polygon, "net": s.LineString}[name]
                    g = make(coords)
                    shapes.append(g.wkb if arrow else g)
                policies: dict[str, Literal["none"]] = {k: "none" for k, v in data.items() if None in v}
                data["geometry"] = shapes
                tables[name] = Table(
                    pa.table(data) if arrow else data,
                    crs="OGC:CRS84",
                    z="m" if name == "chute" else None,
                    nulls=policies,
                    units=units.get(name, {}),
                )
            assert _report(open_map(schema, **tables)) == reference
            assert _report(open_map(schema, recover=True, **tables)) == reference


def test_maps_stay_selected_when_an_import_fails() -> None:
    s = pytest.importorskip("shapely")
    with closing(open_map(schema, corner={"id": ["before"]})) as before:
        with pytest.raises(SchemaError, match="chute.geometry row 0"):
            open_map(schema, chute=Table({"id": [1], "geometry": [s.LineString([(0, 0), (0, 1)])]}, crs="OGC:CRS84"))
        assert core.selected() == before.number and core.id_of(0) == "before"


def test_columns_have_values_even_when_they_look_like_one_id() -> None:
    with pytest.raises(SchemaError, match="corner.id"):
        open_map(schema, corner={"id": "abc"})
    with pytest.raises(SchemaError, match="corner.part_of"):
        open_map(schema, corner={"id": [1], "part_of": "4"})


class _SinglePass:
    def __init__(self, *values: object, size: int) -> None:
        self.values = iter(values)
        self.size = size

    def __iter__(self) -> Iterator[object]:
        return self.values

    def __len__(self) -> int:
        return self.size


def test_reject_short_id_column() -> None:
    with pytest.raises(SchemaError, match="corner.id.*length"):
        with closing(open_map(schema, corner={"id": _SinglePass("one", size=2)})):
            pass


def test_reject_unordered_id_column() -> None:
    with pytest.raises(SchemaError, match="corner.id"):
        with closing(open_map(schema, corner={"id": frozenset(("one", "two"))})):
            pass


def test_text_null_keeps_its_policy_when_read_once() -> None:
    data = {"id": ["one", "two"], "fields": _SinglePass(None, "ok", size=2)}
    fields = schema.module.Property.fields.number
    with closing(open_map(schema, property=Table(data, nulls={"fields": "none"}))):
        assert core.text_of(0, fields) == -2
        assert core.text(core.text_of(1, fields)) == "ok"


def test_prefixes_are_part_of_the_checked_id() -> None:
    with pytest.raises(SchemaError, match="prefix"):
        open_map(schema, corner=Table({"id": []}, prefix="bad prefix"))
    with pytest.raises(SchemaError, match="prefix.*64"):
        open_map(schema, corner=Table({"id": ["0" * 64]}, prefix="C"))
    with pytest.raises(SchemaError, match="twice"):
        open_map(schema, corner=Table({"id": [5]}, prefix="C"), property={"id": ["C5"]})
    with pytest.raises(SchemaError, match="missing corner"):
        open_map(schema, corner=Table({"id": [1], "part_of": ["C1"]}, prefix="C"))
    with closing(
        open_map(schema, corner=Table({"id": [1, 2], "part_of": [2, None]}, prefix="C", nulls={"part_of": "none"}))
    ):
        prop = schema.module.Corner.part_of.number
        assert core.id_of(core.link_at(0, prop, 0)) == "C2"
        assert core.link_count(1, prop) == 0


def test_resolve_a_link_to_a_base_kind_by_source_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "many_targets"
    folder.mkdir()
    (folder / "schema.toml").write_text("""
name = "rides"
version = 1
crs = "OGC:CRS84"
[kind.Frame]
about = "A ride."
[kind.Net]
is = "Frame"
about = "A net."
[kind.Slide]
is = "Frame"
about = "A slide."
[kind.Post]
about = "A support."
[kind.Post.rides]
links = "Frame"
about = "Rides hanging from this post."
""")
    rides = schema_at(folder)
    post = Table({"id": [5], "rides": [[5, 6, 5]]}, prefix="P")
    net = Table({"id": ["5"]}, prefix="N")
    with closing(open_map(rides, post=post, net=net, slide=Table({"id": [6]}, prefix="S"))):
        [p] = core.things(rides.kinds.index(rides.module.Post))
        assert [core.id_of(core.link_at(p, rides.module.Post.rides.number, i)) for i in range(3)] == ["N5", "S6", "N5"]
    with pytest.raises(SchemaError, match="post.rides row 0 link 0.*ambiguous.*N5.*S5"):
        open_map(rides, post=post, net=net, slide=Table({"id": [5, 6]}, prefix="S"))


def batch(kind: Any, name: str) -> SimpleNamespace:
    return SimpleNamespace(
        number=schema.kinds.index(kind),
        ids=[name],
        positions=None,
        names={},
        prefix_bytes=0,
        integer_ids=[False],
        numbers=[],
        texts=[],
        links=[],
    )


def test_failed_table_load_leaves_the_map_ready_to_retry() -> None:
    from array import array

    net, corner = schema.module.Net, schema.module.Corner
    first, last = batch(net, "N"), batch(corner, "C")
    first.positions = SimpleNamespace(
        starts=array("I", [0, 2]), lon=array("q", [0, 10000]), lat=array("q", [0, 0]), heights=None
    )
    first.numbers = [(net.tested_with.number, [250_000.0])]
    first.texts = [(net.age_group.number, ["all"], set())]
    first.links = [(net.corner.number, [[]]), (net.posts.number, [["N"]])]
    last.links = [(corner.part_of.number, [])]
    with closing(Map(schema)) as on, closing(Judge(schema, park.rule("net.tested"))) as judge:
        with pytest.raises(ValueError, match="corner.part_of.*length"):
            core.load_tables([first, last])
        assert not judge.all(record_passes=True).passed
        assert not core.things(first.number)
        last.links = [(corner.part_of.number, [[]])]
        # Source metadata must also pass before any rows appear.
        last.integer_ids = []
        with pytest.raises(ValueError, match="one source type per table id"):
            core.load_tables([first, last])
        assert not on.findings and not core.things(first.number)
        last.integer_ids = [False]
        core.load_tables([first, last])
        assert [f["rule"] for f in on.findings] == ["schema.wrong_link_kind"]
        result = judge.all(record_passes=True)
        assert not result.passed and result.gaps
        on.change(
            {
                "crs": "OGC:CRS84",
                "units": {"net": {"tested_with": "kg"}},
                "net": [
                    dict(
                        id="N",
                        geometry=[[0, 0], [10000, 0]],
                        age_group="all",
                        corner=None,
                        posts=["P"],
                        tested_with=250,
                    )
                ],
                "post": [dict(id="P", geometry=[0, 0])],
            }
        )
        assert not on.findings and judge.all(record_passes=True).passed == ["net.tested/N"]


@pytest.mark.parametrize("recover", [True, False])
def test_a_scalar_cannot_bypass_the_prefix_on_a_list_of_links(recover: bool) -> None:
    pytest.importorskip("numpy")
    posts = Table(
        {"id": ["1", "P:1"], "geometry": [(0, 0), (0, 0.00001)], "age_group": ["all", "all"]},
        crs="OGC:CRS84",
        prefix="P:",
    )

    def slides(value: object) -> Table:
        return Table(
            {"id": ["S"], "geometry": [[(0, 0), (0.00001, 0)]], "posts": [value], "age_group": ["all"]},
            crs="OGC:CRS84",
        )

    with pytest.raises(SchemaError, match=r"slide.posts row 0.*list of ids"):
        open_map(schema, post=posts, slide=slides("P:1"), recover=recover)
    with closing(open_map(schema, post=posts, slide=slides(["P:1"]), recover=recover)) as on:
        assert not on.findings
        with closing(Judge(schema, park.rule("post.near"))) as judge:
            result = judge.all(record_passes=True)
            assert not result.passed
            assert [f["subjects"] for f in result.findings] == [["S", "P:P:1"]]


def test_recovery_requires_one_id_for_a_single_link() -> None:
    def corners(value: object) -> Table:
        return Table({"id": [1, 2], "part_of": [None, value]}, prefix="C:", nulls={"part_of": "none"})

    with pytest.raises(SchemaError, match="corner.part_of row 1.*one id"):
        open_map(schema, corner=corners([1]), recover=True)
    with closing(open_map(schema, corner=corners(1), recover=True)) as on:
        assert not on.findings
        assert core.id_of(core.link_at(1, schema.module.Corner.part_of.number, 0)) == "C:1"


def test_one_row_per_source_id_across_tables() -> None:
    first = batch(schema.module.Corner, "A")
    with closing(Map(schema)) as on:
        other = batch(schema.module.Property, "A")
        with pytest.raises(ValueError, match="property row 1.*A.*unique"):
            core.load_tables([first, other])
        assert not core.things(first.number)
        other.ids = ["B"]
        core.load_tables([first, other])
        assert not on.findings
        assert [core.id_of(t) for t in core.things(first.number)] == ["A"]
        assert [core.id_of(t) for t in core.things(other.number)] == ["B"]


def test_a_forward_link_can_name_a_row_in_the_last_table() -> None:
    with closing(Map(schema)) as on:
        core.load_tables([linked_slide(), framed(schema.module.Post, "P", [0])])
        assert not on.findings
        assert core.id_of(core.link_at(0, schema.module.Slide.posts.number, 0)) == "P"


def empty_batch(kind: Any) -> SimpleNamespace:
    table = batch(kind, "")
    table.ids = []
    table.integer_ids = []
    return table


def framed(kind: Any, name: str, xs: list[int]) -> SimpleNamespace:
    from array import array

    table = batch(kind, name)
    table.positions = SimpleNamespace(
        starts=array("I", [0, len(xs)]), lon=array("q", xs), lat=array("q", [0] * len(xs)), heights=None
    )
    return table


def snapshot() -> str:
    saved = core.Kept.capture(schema.layout, "", "", False, [], None).snapshot
    assert saved is not None
    return saved


def refuse_then_load(on: Map, tables: list[SimpleNamespace]) -> None:
    before = snapshot()
    last = batch(schema.module.Corner, "C")
    last.links = [(schema.module.Corner.part_of.number, [])]
    with pytest.raises(ValueError, match="corner.part_of.*length"):
        core.load_tables([*tables, last])
    assert core.selected() == on.number and snapshot() == before
    last.links = []
    last.integer_ids = []
    with pytest.raises(ValueError, match="one source type"):
        core.load_tables([*tables, last])
    assert core.selected() == on.number and snapshot() == before
    core.load_tables(tables)
    assert core.selected() == on.number


def test_load_retains_the_survey_window() -> None:
    shell = [[-100000, -100000], [100000, -100000], [100000, 100000], [-100000, 100000]]
    covers = {"shell": shell, "kinds": {"corner": "world"}, "incoming_m": {"frame.posts": 3}}
    with closing(Map.of_rows(schema, dict(crs="OGC:CRS84", covers=covers))) as on:
        post = framed(schema.module.Post, "P", [99000])
        refuse_then_load(on, [post, empty_batch(schema.module.Slide), empty_batch(schema.module.Net)])
        assert json.loads(snapshot())["covers"] == covers
        with closing(Judge(schema, park.rule("post.load"))) as judge:
            result = judge.all(record_passes=True)
            assert [(g["key"], g["reason"]) for g in result.gaps] == [("post.load/P", "outside_coverage")]
            assert not result.passed


def linked_slide() -> SimpleNamespace:
    slide = framed(schema.module.Slide, "S", [0, 10000])
    slide.links = [(schema.module.Slide.posts.number, [["P"]])]
    slide.texts = [(schema.module.Slide.age_group.number, ["all"], set())]
    return slide


def test_load_retains_a_supplied_empty_starting_table() -> None:
    with closing(Map.of_rows(schema, dict(crs="OGC:CRS84", net=[]))) as on:
        refuse_then_load(on, [framed(schema.module.Post, "P", [0]), linked_slide()])
        with closing(Judge(schema, park.rule("post.load"))) as judge:
            result = judge.all(record_passes=True)
            assert not result.gaps and result.passed == ["post.load/P"]


def test_load_retains_a_supplied_empty_destination() -> None:
    with closing(Map.of_rows(schema, dict(crs="OGC:CRS84", post=[]))) as on:
        refuse_then_load(on, [linked_slide()])
        assert [finding["rule"] for finding in on.findings] == ["schema.missing_target"]
        with closing(Judge(schema, park.rule("post.near"))) as judge:
            [gap] = judge.all(record_passes=True).gaps
            assert gap["reason"] == "schema"


def test_load_retains_source_fields_and_reports_original_ids() -> None:
    with closing(Map(schema)) as on:
        post = empty_batch(schema.module.Post)
        post.names = {"age_group": "ages"}
        core.load_tables([post])
        fields = json.loads(snapshot())["table_columns"]["post"]
        assert "age_group" in fields

        slide = linked_slide()
        slide.ids = ["S:5"]
        slide.names = {"age_group": "ages", "posts": "supports"}
        slide.prefix_bytes = 2
        slide.integer_ids = [True]
        refuse_then_load(on, [slide])
        after = snapshot()
        assert json.loads(after)["table_columns"]["post"] == fields
        [finding] = on.findings
        assert finding["sources"] == [{"kind": "slide", "id": 5}]

        post.names = {}
        slide.integer_ids = []
        with pytest.raises(ValueError, match="one source type"):
            core.table_sources([post, slide])
        with pytest.raises(ValueError, match="fresh map"):
            core.load_tables([])
        assert snapshot() == after and on.findings == [finding]


@pytest.mark.parametrize("failure", ["populated", "metadata", "short"])
def test_refused_load_keeps_matched_exceptions_without_rejudging(failure: str) -> None:
    profile = """
["post.load"]
version = 1
why = "The smallest children have a separate corner."
except = [{where={age_group="toddlers"}, severity="error"}, {where={age_group="all"}, severity="info"}]
"""
    post = dict(id="P", geometry=[0, 0], age_group="toddlers")
    rows = dict(crs="OGC:CRS84", post=[post], net=[], slide=[])
    with closing(Map(schema)) as other, closing(Map.of_rows(schema, rows)) as on:
        with closing(Judge(schema, park.rule("post.load"), profile)) as judge:
            assert judge.all(record_passes=True).passed == ["post.load/P"]
            notes = judge.notes()
            assert len(notes) == 1 and '"all"' in notes[0]
            if failure == "populated":
                with pytest.raises(ValueError, match="fresh map"):
                    core.load_tables([])
            else:
                other.use()
                bad = batch(schema.module.Corner, "C")
                if failure == "metadata":
                    bad.integer_ids = []
                    message = "one source type"
                else:
                    bad.links = [(schema.module.Corner.part_of.number, [])]
                    message = "corner.part_of.*length"
                with pytest.raises(ValueError, match=message):
                    core.load_tables([framed(schema.module.Post, "Q", [0]), bad])
                on.use()
            assert judge.notes() == notes


def test_refuse_table_headers_before_reading_any_coordinates() -> None:
    # The coordinates would fail a length check. Every header error must
    # win even when it comes from a later table.
    line = framed(schema.module.Chute, "L", [0, 1000])
    line.positions.lat.pop()
    other = batch(schema.module.Corner, "C")
    with closing(Map(schema)):
        with pytest.raises(ValueError, match="chute row 2.*L appears twice"):
            core.load_tables([line, line])
        with pytest.raises(ValueError, match="corner row 1.*unique"):
            core.load_tables([line, batch(schema.module.Corner, "L")])
        with pytest.raises(ValueError, match="no such kind"):
            core.load_tables([line, SimpleNamespace(**(vars(other) | {"number": 255}))])
        other.names = {"unknown": "unknown"}
        with pytest.raises(ValueError, match="corner.*column unknown"):
            core.load_tables([line, other])
        other.names = {}
        other.links = [(schema.module.Corner.part_of.number, [])]
        with pytest.raises(ValueError, match="corner.part_of.*length"):
            core.load_tables([line, other])
        other.links = []
        other.ids = ["bad id"]
        with pytest.raises(ValueError, match="printable ASCII"):
            core.load_tables([line, other])
        other.ids = ["C"]
        with pytest.raises(ValueError, match="position columns"):
            core.load_tables([other, line])
        assert not core.things(other.number)
        line.positions.lat.append(0)
        core.load_tables([other, line])
        assert len(core.things(line.number)) == 1
        line.positions.lat.pop()
        with pytest.raises(ValueError, match="fresh map"):
            core.load_tables([line])


@contextmanager
def _unchanged_map() -> Generator[None]:
    profile = """
["post.load"]
version = 1
why = "The smallest children have a separate corner."
except = [{where={age_group="toddlers"}, severity="error"}, {where={age_group="all"}, severity="info"}]
"""
    shell = [[-100000, -100000], [100000, -100000], [100000, 100000], [-100000, 100000]]
    covers = {"shell": shell, "incoming_m": {"frame.posts": 3}}
    post = dict(id="P", geometry=[0, 0], age_group="toddlers")
    rows = dict(crs="OGC:CRS84", covers=covers, post=[post], net=[], slide=[])
    with closing(Map.of_rows(schema, rows)) as on, closing(Judge(schema, park.rule("post.load"), profile)) as judge:
        before = snapshot()
        assert json.loads(before)["covers"] == covers
        assert judge.all(record_passes=True).passed == ["post.load/P"]
        notes = judge.notes()
        assert len(notes) == 1 and '"all"' in notes[0]
        saved = core.list_new()
        core.list_add(saved, 7.0)
        place = core.place_on(0, 0)
        yield
        assert core.selected() == on.number
        assert judge.notes() == notes
        assert core.list_at(saved, 0) == 7
        assert core.place_lon_ndeg(place) == 0
        assert snapshot() == before


@pytest.mark.parametrize("problem", ["window", "recovered window", "target", "line"])
def test_refused_open_keeps_notes_and_scratch_handles(problem: str) -> None:
    pytest.importorskip("numpy")
    with _unchanged_map():
        if problem.endswith("window"):
            with pytest.raises(SchemaError, match="covers"):
                open_map(schema, covers={"shell": []}, recover=problem.startswith("recovered"))
        elif problem == "target":
            post = Table({"id": [], "geometry": []}, crs="OGC:CRS84")
            data = {"id": ["S"], "geometry": [[(0, 0), (0.00001, 0)]], "posts": [["missing"]]}
            with pytest.raises(SchemaError, match="slide.posts row 0.*missing"):
                open_map(schema, post=post, slide=Table(data, crs="OGC:CRS84"))
        else:
            with pytest.raises(SchemaError, match="chute.geometry row 0"):
                open_map(schema, chute=Table({"id": ["C"], "geometry": [[(0, 0), (0, 1)]]}, crs="OGC:CRS84"))


@pytest.mark.parametrize("recover", [False, True])
@pytest.mark.parametrize(
    ("units", "geometry", "field", "repeated"),
    [
        (["kg", "g"], '{"crs":"OGC:CRS84"}', "tested_with.*unit", True),
        (["g"], '{"crs":"OGC:CRS84"}', "tested_with.*unit", False),
        (["kg"], '{"crs":"EPSG:3857","crs":"OGC:CRS84"}', "geometry.*crs", True),
        (["kg"], '{"crs":"EPSG:3857"}', "geometry.*crs", False),
        (["kg"], '{"crs":"OGC:CRS84","edges":"spherical","edges":"planar"}', "geometry.*edges", True),
        (["kg"], '{"crs":"OGC:CRS84","edges":"spherical"}', "geometry.*edges", False),
    ],
)
def test_last_table_declarations_keep_the_judged_map(
    recover: bool, units: list[str], geometry: str, field: str, repeated: bool
) -> None:
    pa = pytest.importorskip("pyarrow")
    line = struct.pack(">BII4d", 0, 2, 2, 0, 0, 0.00001, 0)

    def net(key: str, weights: list[str], metadata: str) -> Any:
        unit = pa.KeyValueMetadata([("unit", u) for u in weights])
        shape = {"ARROW:extension:name": "geoarrow.wkb", "ARROW:extension:metadata": metadata}
        data = pa.table({"id": [key]})
        data = data.append_column(pa.field("tested_with", pa.int64(), metadata=unit), pa.array([250]))
        data = data.append_column(pa.field("geometry", pa.binary(), metadata=shape), pa.array([line]))
        return data.to_batches()[0]

    first = net("A", ["kg"], '{"crs":"OGC:CRS84"}')
    last = net("B", units, geometry)
    reader = pa.RecordBatchReader.from_batches(first.schema, [first, last])
    why = field + (".*once" if repeated else ".*batch 2")
    chute = Table({"id": ["C"], "geometry": [[(0, 0), (0.00001, 0)]]}, crs="OGC:CRS84")
    with _unchanged_map(), pytest.raises(SchemaError, match=why):
        open_map(schema, chute=chute, net=reader, recover=recover)
    # On a plain Arrow table, geometry metadata is checked while drawing.
    # In strict mode the chute has already been added to the private map.
    if repeated:
        with _unchanged_map(), pytest.raises(SchemaError, match=why):
            open_map(schema, chute=chute, net=last, recover=recover)


@pytest.mark.parametrize("recover", [False, True])
def test_last_table_cannot_supply_a_second_geometry(recover: bool) -> None:
    pytest.importorskip("numpy")
    data = {"id": ["Q"], "outline": [(0, 0)], "geometry": [[0, 0]]}
    last = Table(data, geometry="outline", crs="OGC:CRS84")
    with _unchanged_map(), pytest.raises(SchemaError, match="post.geometry.*already supplied as outline"):
        open_map(schema, corner={"id": ["C"]}, post=last, recover=recover)


@pytest.mark.parametrize("repeat", ["names", "column", "id"])
def test_last_table_is_checked_before_drawing_or_selecting(repeat: str) -> None:
    def unread(index: int) -> None:
        pytest.fail(f"read drawing {index} before checking the last id")

    last = framed(schema.module.Post, "P", [0])
    if repeat == "names":
        last = linked_slide()
        last.ids = ["T"]
        last.names = {"posts": "supports"}
        why = "slide.*column names"
    elif repeat == "column":
        last.texts = [(schema.module.Post.age_group.number, ["all"], set())] * 2
        why = "post.age_group.*once"
    else:
        last.ids = ["S"]
        why = "post row 1.*S.*unique"
    tables = [linked_slide(), last]
    with _unchanged_map(), pytest.raises(ValueError, match="fresh map"):
        core.load_tables(tables)
    with _unchanged_map(), pytest.raises(ValueError, match=why):
        core.open_tables(schema.layout, tables, "", False, unread)


def test_open_checks_every_table_before_copying_drawings(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numpy")
    from loxodrome.ext import _positions

    def unread(*args: Any) -> None:
        pytest.fail("read the first drawing before checking the next table")

    first = Table({"id": ["A"], "geometry": [[(0, 0), (0.00001, 0)]]}, crs="OGC:CRS84")
    with monkeypatch.context() as patch:
        patch.setattr(_positions, "python_positions", unread)
        with pytest.raises(SchemaError, match="no_table: expected a table"):
            open_map(schema, chute=first, no_table={"id": []})
        with pytest.raises(SchemaError, match="property.id row 0.*twice"):
            open_map(schema, chute=first, property={"id": ["A"]})
        with pytest.raises(SchemaError, match="property.typo"):
            open_map(schema, chute=first, property={"id": ["B"], "typo": ["ok"]})
    with closing(open_map(schema, chute=first, property={"id": ["B"]})) as on:
        assert not on.findings


def test_open_releases_each_table_drawing_before_converting_the_next(monkeypatch: pytest.MonkeyPatch) -> None:
    import weakref

    pytest.importorskip("numpy")
    from loxodrome.ext import _positions

    draw = _positions.python_positions
    converted: list[weakref.ReferenceType[Any]] = []

    def track(*args: Any) -> _positions.Positions:
        assert all(old() is None for old in converted)
        points = draw(*args)
        converted.append(weakref.ref(points.lon))
        return points

    monkeypatch.setattr(_positions, "python_positions", track)
    a = Table({"id": ["A"], "geometry": [[(0, 0), (0.00001, 0)]]}, crs="OGC:CRS84")
    b = Table({"id": ["B"], "geometry": [(0, 0)]}, crs="OGC:CRS84")
    with closing(open_map(schema, chute=a, post=b)) as on:
        assert not on.findings
        assert len(converted) == 2 and all(old() is None for old in converted)


def test_direct_load_stops_before_asking_for_the_next_table() -> None:
    table = batch(schema.module.Corner, "C")
    table.links = [(schema.module.Corner.part_of.number, [])]
    with closing(Map(schema)):
        with pytest.raises(ValueError, match="corner.part_of.*length"):
            core.load_tables([table, object()])
        table.links = [(schema.module.Corner.part_of.number, [[]])]
        core.load_tables([table])
        with pytest.raises(ValueError, match="fresh map"):
            core.load_tables([object()])


@pytest.mark.parametrize("keys", ["AB", "BA", "ABC", "CBA"])
def test_native_post_batches_are_one_table(keys: str) -> None:
    post = schema.module.Post
    batches = [framed(post, key, [i]) for i, key in enumerate(keys)]
    batches.insert(1, empty_batch(schema.module.Net))
    batches.insert(1, empty_batch(schema.module.Slide))
    bad = [*batches[:-1], batches[0]]
    with closing(Map(schema)) as on, closing(Judge(schema, park.rule("post.load"))) as judge:
        before = snapshot()
        with pytest.raises(ValueError, match=f"post row {len(keys)}.*{keys[0]} appears twice"):
            core.load_tables(bad)
        assert snapshot() == before
        core.load_tables(batches)
        assert not on.findings
        assert [core.id_of(t) for t in core.things(schema.kinds.index(post))] == list(keys)
        assert not json.loads(snapshot())["ordinals"]
        passed = judge.all(record_passes=True).passed
        assert passed and sorted(passed) == sorted(f"post.load/{key}" for key in keys)
    for attempt in (batches, bad):
        with _unchanged_map(), pytest.raises(ValueError, match="fresh map"):
            core.load_tables(attempt)


@pytest.mark.parametrize("keys", ["AB", "ABC"])
@pytest.mark.parametrize("arrow", [False, True])
def test_links_and_duplicate_ids_between_batches(keys: str, arrow: bool) -> None:
    corner = schema.module.Corner

    def load(ids: str) -> Map:
        rows = [{"id": [key], "part_of": [target]} for key, target in zip(ids, ids[1:] + ids[:1], strict=True)]
        if arrow:
            pa = pytest.importorskip("pyarrow")
            batches = [pa.record_batch(row) for row in rows]
            return open_map(schema, corner=pa.RecordBatchReader.from_batches(batches[0].schema, batches))
        native = [_read(schema, corner, Table(row), {}, None) for row in rows]
        loaded = Map._from_tables(schema, native, None, False, lambda _: None)
        assert isinstance(loaded, Map)
        return loaded

    duplicate = keys[:-1] + keys[0]
    with _unchanged_map(), pytest.raises(SchemaError, match="A appears twice"):
        load(duplicate)
    for previous in ([], [{"id": "old"}]):
        with closing(Map.of_rows(schema, dict(crs="OGC:CRS84", corner=previous))) as on:
            before = snapshot()
            with pytest.raises(SchemaError, match="A appears twice"):
                load(duplicate)
            assert core.selected() == on.number and snapshot() == before
            with closing(load(keys)) as loaded:
                assert not loaded.findings
                things = core.things(schema.kinds.index(corner))
                assert [core.id_of(t) for t in things] == list(keys)
                assert [core.id_of(core.link_at(t, corner.part_of.number, 0)) for t in things] == list(
                    keys[1:] + keys[:1]
                )
            on.use()
            assert snapshot() == before


def test_native_batches_keep_rejected_rows_and_source_types_in_order() -> None:
    posts = [framed(schema.module.Post, key, [0]) for key in ["A", "2", "B"]]
    posts[1].integer_ids = [True]
    posts[1].positions.lat[0] = 91_000_000_000
    with closing(Map(schema)) as on:
        core.load_tables(posts)
        [finding] = on.findings
        assert finding["row"] == 2 and finding["sources"] == [{"kind": "post", "id": 2}]
        assert json.loads(snapshot())["ordinals"] == {"B": 3}


def test_native_batches_must_agree_on_units() -> None:
    pytest.importorskip("numpy")

    def net(key: str, unit: str) -> object:
        data = {"id": [key], "geometry": [[(0, 0), (0.00001, 0)]], "tested_with": [250]}
        return _read(schema, schema.module.Net, Table(data, crs="OGC:CRS84", units={"tested_with": unit}), {}, None)

    with closing(Map(schema)):
        before = snapshot()
        with pytest.raises(ValueError, match="net.*units"):
            core.load_tables([net("A", "kg"), net("B", "g")])
        assert snapshot() == before
        core.load_tables([net("A", "kg"), net("B", "kg")])
        assert [core.number_of(t, schema.module.Net.tested_with.number) for t in (0, 1)] == [250000, 250000]


def test_same_length_prefixes_can_disagree_across_batches() -> None:
    def corner(prefix: str) -> object:
        return _read(schema, schema.module.Corner, Table({"id": [1]}, prefix=prefix), {}, None)

    with closing(Map(schema)):
        before = snapshot()
        with pytest.raises(ValueError, match="corner.*prefix"):
            core.load_tables([corner("C:"), corner("D:")])
        assert snapshot() == before


@pytest.mark.parametrize(
    ("key", "integer", "prefix_bytes", "why"),
    [
        ("west", True, 0, 'pit row 2: "west" is marked as an integer.*mark the id as text'),
        ("a b", True, 0, "pit row 2: give an id of 1 to 64 printable"),
        ("2", True, 1, 'pit row 2: "2" has nothing after its 1-byte prefix. Check the length'),
        ("2", False, 2, 'pit row 2: "2" has nothing after its 2-byte prefix. Check the length'),
    ],
)
def test_a_bad_source_id_names_its_table_and_row(key: str, integer: bool, prefix_bytes: int, why: str) -> None:
    def unread(index: int) -> None:
        pytest.fail(f"read drawing {index} before checking the ids")

    pit = batch(schema.module.Pit, "P:1")
    pit.ids, pit.integer_ids, pit.prefix_bytes = ["P:1", key], [False, integer], prefix_bytes
    before = [batch(schema.module.Corner, "C"), pit]
    with closing(Map(schema)):
        with pytest.raises(ValueError, match=why):
            core.load_tables(before)
        with pytest.raises(ValueError, match=why):
            core.table_sources(before)
    for recover in (False, True):
        with _unchanged_map(), pytest.raises(ValueError, match=why):
            core.open_tables(schema.layout, before, "", recover, unread)
    with _unchanged_map(), pytest.raises(ValueError, match=why):
        core.table_sources(before)


def test_source_ids_count_rows_across_batches_that_agree_on_a_prefix() -> None:
    first, last = batch(schema.module.Pit, "1"), batch(schema.module.Pit, "west")
    last.integer_ids = [True]
    with closing(Map(schema)):
        with pytest.raises(ValueError, match='pit row 2: "west"'):
            core.load_tables([first, batch(schema.module.Corner, "C"), last])
        last.ids, last.prefix_bytes = ["2"], 1
        with pytest.raises(ValueError, match="pit: use the same column names, id prefix"):
            core.load_tables([first, last])


@pytest.mark.parametrize("column", [False, True])
@pytest.mark.parametrize("recover", [False, True])
def test_repeated_name_in_the_last_mapping_preserves_the_judged_map(column: bool, recover: bool) -> None:
    pytest.importorskip("numpy")

    class Repeated(dict[str, Any]):
        def getall(self, key: str) -> list[Any]:
            return [self[key]] * (2 if key == "tested_with" else 1)

    data = {"id": ["N"], "geometry": [[(0, 0), (0.00001, 0)]], "tested_with": [250]}
    units = {"tested_with": "kg"}
    net = Table(Repeated(data) if column else data, crs="OGC:CRS84", units=units if column else Repeated(units))
    with _unchanged_map(), pytest.raises(SchemaError, match="tested_with.*once"):
        open_map(schema, corner={"id": ["C"]}, net=net, recover=recover)
