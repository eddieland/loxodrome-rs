"""Ownership of coordinates and nulls through Arrow, with and without extension registration."""

import json
import math
import re
import struct
import subprocess
import sys
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.ext.tables import Table, open_map, to_arrow
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

pa = pytest.importorskip("pyarrow")
park = Use(Path("tests/park"))
schema = park.schema
point = struct.pack(">BIdd", 0, 1, 120, 4)


def _native(kind: str, data: Any, **metadata: Any) -> Any:
    field = pa.field(
        "geometry",
        data.type,
        metadata={
            "ARROW:extension:name": f"geoarrow.{kind}",
            "ARROW:extension:metadata": json.dumps({"crs": "OGC:CRS84", **metadata}),
        },
    )
    return pa.table({"id": range(len(data))}).append_column(field, data)


def test_separated_coordinates_across_slices() -> None:
    xy = pa.struct([pa.field(name, pa.float64(), nullable=False) for name in "xy"])
    points = pa.array([(0, 0), (180.0, -1.5e-9), (-179.5, 90.0)], type=xy)
    data = _native("point", pa.chunked_array([points.slice(1, 1), points.slice(0, 0), points.slice(2)]))
    with closing(open_map(schema, post=data)):
        a, b = (core.place_on(i, 0) for i in (0, 1))
        assert (core.place_lat_ndeg(a), core.place_lon_ndeg(a)) == (-2, -180_000_000_000)
        assert (core.place_lat_ndeg(b), core.place_lon_ndeg(b)) == (90_000_000_000, 0)
    with pytest.raises(SchemaError, match="post.geometry.*3857"):
        open_map(schema, post=Table(_native("point", points, crs="EPSG:3857"), crs="OGC:CRS84"))
    with pytest.raises(SchemaError, match="post.geometry.*edges"):
        open_map(schema, post=_native("point", points, edges="spherical"))


def test_posts_past_the_first_8192_rows_keep_their_own_places() -> None:
    count = 8194
    xy = pa.struct([pa.field(name, pa.float64(), nullable=False) for name in "xy"])
    points = pa.array([(i / 1e6, -i / 1e6) for i in range(count)], type=xy)
    wkb = pa.array([struct.pack("<BIdd", 1, 1, i / 1e6, -i / 1e6) for i in range(count)])
    for data in (
        _native("point", points),
        _native("point", pa.chunked_array([points.slice(0, 5000), points.slice(5000)])),
        pa.table({"id": range(count), "geometry": wkb}),
    ):
        with closing(open_map(schema, post=Table(data, crs="OGC:CRS84"))) as on:
            assert not on.findings
            assert len(core.things(schema.kinds.index(schema.module.Post))) == count
            for i in (0, 4999, 5000, 8191, 8192, 8193):
                place = core.place_on(i, 0)
                assert core.id_of(i) == str(i)
                assert (core.place_lon_ndeg(place), core.place_lat_ndeg(place)) == (i * 1000, -i * 1000)


def test_arrow_drawings_are_read_in_blocks_of_8192_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.ext import _arrow

    read = []
    geometry = _arrow.geometry

    def spy(data: Any, kind: Any, table: Table, offset: int = 0) -> Any:
        read.append((offset, len(data)))
        return geometry(data, kind, table, offset)

    monkeypatch.setattr(_arrow, "geometry", spy)
    data = pa.table({"id": range(8194), "geometry": [point] * 8194})
    with closing(open_map(schema, post=Table(data, crs="OGC:CRS84"))) as on:
        assert not on.findings
    assert read == [(0, 8192), (8192, 2)]


def test_a_chunk_for_each_row_is_read_once(monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.ext import _arrow

    class Unsliced:
        """Slicing a table walks all chunks before the cut, again for each block."""

        def __init__(self, data: Any) -> None:
            self.data = data

        def __getattr__(self, name: str) -> Any:
            assert name != "slice", "cut the whole table once for each block"
            return getattr(self.data, name)

        def __getitem__(self, name: str) -> Any:
            return self.data[name]

    as_table = _arrow.as_table
    monkeypatch.setattr(_arrow, "as_table", lambda *args: Unsliced(as_table(*args)))
    xy = pa.struct([pa.field(name, pa.float64(), nullable=False) for name in "xy"])
    data = _native("point", pa.array([(i / 1e6, 0.0) for i in range(8194)], type=xy))
    single = pa.Table.from_batches(data.to_batches(max_chunksize=1))
    assert single["geometry"].num_chunks == 8194
    with closing(open_map(schema, post=single)) as on:
        assert not on.findings
        assert [core.place_lon_ndeg(core.place_on(i, 0)) for i in range(8194)] == [i * 1000 for i in range(8194)]


@pytest.mark.parametrize("lengths", [[7], [3, 3, 1], [1] * 7, [0, 5, 0, 2, 0], [4, 3], [2, 5]])
def test_blocks_keep_every_row_and_the_declarations(lengths: list[int]) -> None:
    from loxodrome.ext._arrow import blocks

    rows = pa.array(range(sum(lengths)))
    starts = [sum(lengths[:i]) for i in range(len(lengths))]
    column = pa.chunked_array([rows.slice(at, n) for at, n in zip(starts, lengths)], type=rows.type)
    layout = pa.schema([pa.field("n", rows.type, metadata={"unit": "m"})], metadata={"geo": "{}"})
    data = pa.Table.from_arrays([column], schema=layout)
    for size in range(1, 9):
        cut = list(blocks(data, "n", size))
        assert [len(one) for one in cut] == [min(size, 7 - at) for at in range(0, 7, size)]
        assert [n for one in cut for n in one["n"].to_pylist()] == list(range(7))
        assert all(one.schema.equals(layout, check_metadata=True) for one in cut)


_LINE = [(0.0, 0.0), (0.00001, 0.0)]
_RING = [(0.0, 0.0), (0.00001, 0.0), (0.0, 0.00001), (0.0, 0.0)]


def _wkb_line(coords: Sequence[tuple[float, ...]]) -> bytes:
    flat = [v for vertex in coords for v in vertex]
    return struct.pack(f"<BII{len(flat)}d", 1, 1002 if len(coords[0]) == 3 else 2, len(coords), *flat)


@pytest.mark.parametrize("null_before", [False, True])
@pytest.mark.parametrize(
    ("kind", "good", "bad", "z", "why"),
    [
        ("chute", _wkb_line(_LINE), b"short", None, "invalid WKB"),
        ("chute", _wkb_line([(*v, 0.0) for v in _LINE]), _wkb_line(_LINE), "m", "expected XYZ, got XY"),
        ("chute", _wkb_line(_LINE), _wkb_line([(*v, 0.0) for v in _LINE]), None, "Z differs from declaration"),
        ("chute", _wkb_line(_LINE), _wkb_line([(0.0, 0.0), (181.0, 0.0)]), None, "longitude outside"),
        ("chute", _LINE, _LINE[:1], None, "fewer than 2 positions"),
        ("chute", _LINE, [(0.0, 0.0), (181.0, 0.0)], None, "longitude outside"),
        ("chute", _LINE, [(0.0, 0.0), None], None, "null geometry or vertex"),
        ("pit", [_RING], [[*_RING[:3], (0.0, 0.00002)]], None, "ring must close"),
        ("pit", [_RING], [_RING, _RING], None, "empty polygon or hole"),
    ],
)
def test_a_bad_drawing_past_the_first_8192_rows_names_its_source_row(
    kind: str, good: Any, bad: Any, z: Any, why: str, null_before: bool
) -> None:
    drawings = [good] * 8192 + [None if null_before else good, bad, good]
    storage = pa.binary()
    encoding = "wkb"
    if not isinstance(good, bytes):
        storage = pa.list_(pa.struct([(name, pa.float64()) for name in "xy"]))
        encoding = "linestring"
        if kind == "pit":
            storage, encoding = pa.list_(storage), "polygon"
    data = _native(encoding, pa.array(drawings, type=storage))
    with pytest.raises(SchemaError, match=f"{kind}.geometry row 8193: .*{why}"):
        open_map(schema, **{kind: Table(data, z=z)})


@pytest.mark.parametrize("height", [0.001, 0.0005])
def test_interleaved_and_big_endian_heights(height: float) -> None:
    xyz = pa.list_(pa.field("xyz", pa.float64(), nullable=False), 3)
    coords = [(1.0, 1.0, -height), (1.000001, 1.0, height)]
    lines = pa.array([coords], type=pa.list_(pa.field("vertices", xyz, nullable=False)))
    wkb = struct.pack(">BII6d", 0, 1002, 2, *coords[0], *coords[1])
    for data in [
        _native("linestring", lines),
        pa.table({"id": [0], "geometry": pa.array([wkb], type=pa.large_binary())}),
    ]:
        table = Table(data, crs="OGC:CRS84", z="m")
        if height == 0.0005:
            with pytest.raises(SchemaError, match="whole millimetres"):
                open_map(schema, chute=table)
            with closing(open_map(schema, chute=table, recover=True)) as on:
                assert [f["rule"] for f in on.findings] == ["schema.height"]
            continue
        with closing(open_map(schema, chute=table)):
            assert [
                core.geometry_height(core.geometry_of(0, schema.module.Chute.geometry.number, 2), core.place_on(0, i))
                for i in (0, 1)
            ] == [-1000, 1000]


def test_null_height_in_a_later_arrow_chunk() -> None:
    xyz = pa.list_(pa.field("xyz", pa.float64(), nullable=False), 3)
    coords = [(1.0, 1.0, -0.001), (1.000001, 1.0, 0.001)]
    lines = pa.array([coords], type=pa.list_(pa.field("vertices", xyz, nullable=False)))
    bad = pa.array([coords, [coords[0], (1.0, 1.0, None)]], type=lines.type)
    with pytest.raises(SchemaError, match="chute.geometry row 2.*height"):
        open_map(schema, chute=Table(_native("linestring", pa.chunked_array([lines, bad])), z="m"))


@pytest.mark.parametrize(("x", "y"), [(math.nan, 0), (0, math.nan)])
def test_nan_in_the_plan_is_still_invalid(x: float, y: float) -> None:
    line = struct.pack("<BII6d", 1, 0x80000002, 2, 0, 0, 1, x, y, 0)
    data = Table(pa.table({"id": [0], "geometry": [line]}), crs="OGC:CRS84", z="m")
    with pytest.raises(SchemaError, match="chute.geometry row 0.*(longitude|latitude)"):
        open_map(schema, chute=data)
    with closing(open_map(schema, chute=data, recover=True)) as on:
        [problem] = on.findings
        assert problem["rule"] == "schema.geometry"


def test_sliced_lines_match_json_after_releasing_source() -> None:
    rows: dict[str, Any] = {
        "crs": "OGC:CRS84",
        "chute": [
            {"id": "3", "geometry": [[0, 0, 0], [10_000, 0, 2000]], "is_wet": False},
            {"id": "8", "geometry": [[0, 1000, 0], [10_000, 1000, 1], [20_000, 1000, -2000]]},
        ],
    }

    def snapshot() -> tuple[Any, ...]:
        wet = schema.module.Chute.is_wet.number
        assert core.number_of(0, wet) == 0 and math.isnan(core.number_of(1, wet))
        assert [core.position_count(i) for i in (0, 1)] == [2, 3]
        with closing(Judge(schema, park.rule("chute.steep"))) as judge:
            outcome = judge.all().sorted()
            return outcome.findings, outcome.gaps, outcome.not_in_data, to_arrow(outcome, geometry=True).to_pylist()

    with closing(Map.of_rows(schema, rows)):
        expected = snapshot()
        assert len(expected[0]) == 2
        for finding, arrow, source in zip(expected[0], expected[3], (3, 8), strict=True):
            finding["sources"] = [{"kind": "chute", "id": source}]
            arrow["sources"] = [{"kind": "chute", "id": str(source), "integer": True}]

    digits = [999.0, 999.0, 999.0]  # An invalid vertex outside the slice.
    for row in rows["chute"]:
        for lon, lat, height in row["geometry"]:
            digits.extend((lon / 1e9, lat / 1e9, float(height)))
    raw = bytearray(struct.pack(f"<{len(digits)}d", *digits))
    child = pa.Array.from_buffers(pa.float64(), len(digits), [None, pa.py_buffer(raw)])
    xyz = pa.list_(pa.field("xyz", pa.float64(), nullable=False), 3)
    vertices = pa.FixedSizeListArray.from_arrays(child, type=xyz)
    lines = pa.LargeListArray.from_arrays([0, 1, 3, 6], vertices)
    data = _native("linestring", pa.chunked_array([lines.slice(1, 1), lines.slice(0, 0), lines.slice(2)]))
    data = data.set_column(0, "id", pa.array([3, 8])).append_column("is_wet", pa.array([False, None]))
    with closing(open_map(schema, chute=Table(data, z="mm", nulls={"is_wet": "unknown"}))):
        del data, lines, vertices, child
        raw[:] = b"\0" * len(raw)
        del raw
        assert snapshot() == expected


def test_arrow_field_cannot_declare_two_units() -> None:
    metadata = pa.KeyValueMetadata([("unit", "kg"), ("unit", "g")])
    field = pa.field("tested_with", pa.int64(), metadata=metadata)
    data = pa.table({"id": [], "geometry": pa.array([], pa.binary())}).append_column(field, pa.array([], pa.int64()))
    with pytest.raises(SchemaError, match="net.tested_with.*unit.*once"):
        open_map(schema, net=Table(data, crs="OGC:CRS84"))


def test_arrow_schema_cannot_declare_geo_twice() -> None:
    data = pa.table({"id": [1], "geometry": [point]})
    metadata = pa.KeyValueMetadata([("other", "x"), ("geo", "{}"), ("geo", "{}")])
    with pytest.raises(SchemaError, match="post.geometry.*geo.*once"):
        open_map(schema, post=data.replace_schema_metadata(metadata))


def _net_batch(*units: str, i: int = 0) -> Any:
    line = struct.pack(">BII4d", 0, 2, 2, 0, 0, 0.00001, 0)
    meta = pa.KeyValueMetadata([("unit", unit) for unit in units])
    field = pa.field("tested_with", pa.int64(), metadata=meta)
    data = pa.table({"id": [f"N{i}"], "geometry": [line]}).append_column(field, pa.array([250 + i]))
    return data.to_batches()[0]


@pytest.mark.parametrize("reverse", [False, True])
def test_reader_ignores_unrelated_batch_metadata(reverse: bool) -> None:
    batches = []
    for i in (1, 0) if reverse else (0, 1):
        batch = _net_batch("kg", i=i)
        index = {"kind": "range", "name": None, "start": i, "stop": i + 1, "step": 1}
        field = batch.schema.field("tested_with").with_metadata({"unit": "kg", "source": str(i)})
        batch = batch.set_column(2, field, batch.column(2))
        batches.append(batch.replace_schema_metadata({"pandas": json.dumps({"index_columns": [index]})}))

    def weights(source: Any) -> list[tuple[str, float]]:
        with closing(open_map(schema, net=Table(source, crs="OGC:CRS84"))):
            prop = schema.module.Net.tested_with.number
            return [(core.id_of(n), core.number_of(n, prop)) for n in range(2)]

    reader = pa.RecordBatchReader.from_batches(batches[0].schema, batches)
    assert weights(reader) == weights(pa.Table.from_batches(batches))


@pytest.mark.parametrize("stream", [False, True])
def test_pyarrow_alone_can_read_batches_and_streams(monkeypatch: pytest.MonkeyPatch, stream: bool) -> None:
    monkeypatch.setitem(sys.modules, "nanoarrow", None)
    data = pa.Table.from_batches([_net_batch("kg")])

    class Stream:
        def __arrow_c_stream__(self) -> Any:
            return data.__arrow_c_stream__()

    source = Stream() if stream else data.to_reader()
    with closing(open_map(schema, net=Table(source, crs="OGC:CRS84"))):
        assert core.id_of(0) == "N0"


@pytest.mark.parametrize("without_nanoarrow", [False, True])
@pytest.mark.parametrize(("unit", "units"), [("kg", ["g"]), ("g", ["kg"]), ("kg", ["g", "kg"]), ("kg", ["kg", "g"])])
def test_each_batch_must_agree_with_the_reader(
    monkeypatch: pytest.MonkeyPatch, without_nanoarrow: bool, unit: str, units: list[str]
) -> None:
    if without_nanoarrow:
        monkeypatch.setitem(sys.modules, "nanoarrow", None)

    first = _net_batch(unit).slice(0, 0)
    reader = pa.RecordBatchReader.from_batches(first.schema, [first, _net_batch(*units)])
    why = r"net.tested_with.*unit.*once" if len(units) > 1 else rf"net.tested_with.*\b{unit}\b.*\b{units[0]}\b"
    with pytest.raises(SchemaError, match=why):
        open_map(schema, net=Table(reader, crs="OGC:CRS84"))
    with closing(
        open_map(
            schema, net=Table(pa.RecordBatchReader.from_batches(first.schema, [_net_batch(unit)]), crs="OGC:CRS84")
        )
    ):
        pass


@pytest.mark.parametrize("without_nanoarrow", [False, True])
@pytest.mark.parametrize("source", ["field", "extension", "parquet"])
@pytest.mark.parametrize(
    ("left", "right", "conflict"),
    [
        ('{"crs":"OGC:CRS84"}', '{"crs": "OGC:CRS84"}', None),
        ('{"crs":"OGC:CRS84","edges":"planar"}', '{"edges":"planar","crs":"OGC:CRS84"}', None),
        ('{"crs":"OGC:CRS84"}', '{"crs":"OGC:CRS84","edges":"planar","note":"other"}', None),
        ("", '{"edges":"planar"}', None),
        ('{"crs":"OGC:CRS84"}', '{"crs":"EPSG:3857"}', "crs"),
        ('{"crs":"OGC:CRS84"}', '{"crs":"OGC:CRS84","edges":"spherical"}', "edges"),
    ],
)
def test_reader_compares_geometry_declarations(
    monkeypatch: pytest.MonkeyPatch, without_nanoarrow: bool, source: str, left: str, right: str, conflict: str | None
) -> None:
    if without_nanoarrow:
        monkeypatch.setitem(sys.modules, "nanoarrow", None)

    class Wkb(pa.ExtensionType):  # type: ignore[name-defined, misc]
        def __init__(self, text: str) -> None:
            self.text = text
            super().__init__(pa.binary(), "geoarrow.wkb")

        def __arrow_ext_serialize__(self) -> bytes:
            return self.text.encode()

        @classmethod
        def __arrow_ext_deserialize__(cls, storage: Any, encoded: bytes) -> "Wkb":
            return cls(encoded.decode())

    def batch(i: int, text: str) -> Any:
        data = pa.table({"id": [i]})
        if source == "parquet":
            data = data.append_column("geometry", pa.array([point]))
            if text:
                spec = {"encoding": "WKB", "geometry_types": ["Point"], **json.loads(text)}
                geo = json.dumps({"version": "1.1.0", "columns": {"geometry": spec}})
                data = data.replace_schema_metadata({"geo": geo})
        elif source == "extension":
            data = data.append_column("geometry", pa.ExtensionArray.from_storage(Wkb(text), pa.array([point])))
        else:
            meta = {"ARROW:extension:name": "geoarrow.wkb", "ARROW:extension:metadata": text}
            data = data.append_column(pa.field("geometry", pa.binary(), metadata=meta), pa.array([point]))
        return data.to_batches()[0]

    a, b = batch(1, left), batch(2, right)
    if conflict:
        with pytest.raises(SchemaError, match=f"post.geometry.*{conflict}"):
            open_map(schema, post=b)
    for first, second in [(a, b), (b, a)]:
        reader = pa.RecordBatchReader.from_batches(first.schema, [first, second])
        if conflict:
            with pytest.raises(SchemaError, match=f"post.geometry.*{conflict}"):
                open_map(schema, post=reader)
        else:
            with closing(open_map(schema, post=Table(reader, crs=None if left else "OGC:CRS84"))):
                assert {core.id_of(0), core.id_of(1)} == {"1", "2"}


@pytest.mark.parametrize("source", ["reader", "stream", "convertible"])
@pytest.mark.parametrize("reverse", [False, True])
def test_registered_reader_checks_original_crs(source: str, reverse: bool) -> None:
    pytest.importorskip("geoarrow.pyarrow")
    if source != "reader":
        pytest.importorskip("nanoarrow")
    a, b = ("OGC:CRS84", "EPSG:3857") if reverse else ("EPSG:3857", "OGC:CRS84")
    meta = {"ARROW:extension:name": "geoarrow.wkb", "ARROW:extension:metadata": f'{{"crs":"{a}","crs":"{b}"}}'}
    data = pa.table({"id": [1]}).append_column(pa.field("geometry", pa.binary(), metadata=meta), pa.array([point]))

    class Stream:
        def __arrow_c_stream__(self, requested_schema: Any = None) -> Any:
            return data.__arrow_c_stream__(requested_schema)

    class Convertible(Stream):
        def to_arrow(self) -> Any:
            return pa.table(self)

    with pytest.raises(SchemaError, match="post.geometry.*crs.*once"):
        open_map(schema, post={"reader": data.to_reader(), "stream": Stream(), "convertible": Convertible()}[source])


@pytest.mark.parametrize("parquet", [False, True])
def test_geometry_metadata_cannot_replace_the_crs(parquet: bool) -> None:
    crs = r'"crs":"EPSG:3857","cr\u0073":"OGC:CRS84"'
    data = pa.table({"id": [1], "geometry": [point]})
    if parquet:
        geo = '{"version":"1.1.0","columns":{"geometry":{"encoding":"WKB","geometry_types":["Point"],' + crs + "}}}"
        data = data.replace_schema_metadata({"geo": geo})
    else:
        meta = {"ARROW:extension:name": "geoarrow.wkb", "ARROW:extension:metadata": "{" + crs + "}"}
        data = data.set_column(1, pa.field("geometry", pa.binary(), metadata=meta), data[1])
    with pytest.raises(SchemaError, match="post.geometry.*crs.*once"):
        open_map(schema, post=data)
    # A bad declaration belongs to the reader, even before the first row.
    reader = data.to_reader()
    with pytest.raises(SchemaError, match="post.geometry.*crs.*once"):
        open_map(schema, post=reader)
    assert reader.read_next_batch().num_rows == 1


def test_geoparquet_batches_can_have_different_bounds_but_not_different_crs() -> None:
    def batch(crs: str, y: int) -> Any:
        field = {"encoding": "WKB", "geometry_types": ["Point"], "crs": crs, "bbox": [120, y, 120, y]}
        geo = json.dumps({"version": "1.1.0", "columns": {"geometry": field}})
        data = pa.table({"id": [y], "geometry": [struct.pack(">BIdd", 0, 1, 120, y)]})
        return data.replace_schema_metadata({"geo": geo}).to_batches()[0]

    first = batch("OGC:CRS84", 4)
    reader = pa.RecordBatchReader.from_batches(first.schema, [first, batch("OGC:CRS84", 5)])
    with closing(open_map(schema, post=reader)):
        assert core.id_of(1) == "5"
    reader = pa.RecordBatchReader.from_batches(first.schema, [first, batch("EPSG:3857", 5)])
    with pytest.raises(SchemaError, match="post.geometry.*crs.*CRS84.*3857"):
        open_map(schema, post=reader)


def test_geoparquet_requires_an_explicit_crs() -> None:
    def data(**spec: Any) -> Any:
        geo = {
            "version": "1.1.0",
            "primary_column": "loc",
            "columns": {"loc": {"encoding": "WKB", "geometry_types": ["Point"], **spec}},
        }
        return pa.table({"code": [1], "loc": [point]}).replace_schema_metadata({"geo": json.dumps(geo)})

    with pytest.raises(SchemaError, match="post.loc.*crs"):
        open_map(schema, post=Table(data(), id="code", geometry="loc"))
    with closing(open_map(schema, post=Table(data(crs="OGC:CRS84"), id="code", geometry="loc"))):
        assert core.place_lon_ndeg(core.place_on(0, 0)) == 120_000_000_000
    with pytest.raises(SchemaError, match="post.loc.*crs"):
        open_map(schema, post=Table(data(crs=None), id="code", geometry="loc"))
    with pytest.raises(SchemaError, match="post.loc.*encoding"):
        open_map(schema, post=Table(data(encoding="polygon"), id="code", geometry="loc"))


@pytest.mark.parametrize("bad", [None, b"", point[:-1], point + b"!", struct.pack("<BIddd", 1, 2001, 1, 2, 3)])
def test_invalid_wkb(bad: bytes | None) -> None:
    reason = "schema.geometry/2@geometry" if bad is None else "WKB"
    with pytest.raises(SchemaError, match=f"post.geometry row 1.*{reason}"):
        open_map(schema, post=Table(pa.table({"id": [1, 2], "geometry": [point, bad]}), crs="OGC:CRS84"))


def test_check_empty_types_and_link_lists() -> None:
    with pytest.raises(SchemaError, match="corner.id.*type"):
        open_map(schema, corner=pa.table({"id": pa.array([], type=pa.float64())}))
    with pytest.raises(SchemaError, match="property.kinds row 1 link 1"):
        open_map(schema, property=pa.table({"id": [1, 2], "kinds": [[], [1, None]]}))
    with pytest.raises(SchemaError, match="post.carries.*reverse"):
        open_map(schema, post=Table(pa.table({"id": [1], "geometry": [point], "carries": [[]]}), crs="OGC:CRS84"))
    with pytest.raises(SchemaError, match="post.age_group row 1"):
        open_map(
            schema,
            post=Table(
                pa.table({"id": [1, 2], "geometry": [point, point], "age_group": ["all", "bogus"]}), crs="OGC:CRS84"
            ),
        )


def test_required_link_through_geoparquet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pq = pytest.importorskip("pyarrow.parquet")
    crs = pytest.importorskip("pyproj").CRS("OGC:CRS84").to_json_dict()
    from tests import undrawn_walk

    folder = Path("parquet_walks")
    undrawn_walk.pace(tmp_path / folder)
    monkeypatch.chdir(tmp_path)
    park = Use(folder)
    schema = park.schema
    geo = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {"geometry": {"encoding": "WKB", "geometry_types": ["LineString"], "crs": crs}},
    }
    line = struct.pack("<BII4d", 1, 2, 2, 120, 4, 120.00001, 4)
    kerbs = pa.table({"id": ["K"], "geometry": [line]}).replace_schema_metadata({"geo": json.dumps(geo)})
    walks = pa.table({"id": [1, 2, 3], "pace": [100, 100, 101], "kerb": [None, [], ["K"]]})
    pq.write_table(kerbs, tmp_path / "kerbs.parquet")
    pq.write_table(walks, tmp_path / "walks.parquet", row_group_size=1)
    with (
        closing(
            open_map(
                schema,
                recover=True,
                walk=Table(pq.read_table(tmp_path / "walks.parquet"), nulls={"kerb": "unknown"}),
                kerb=pq.read_table(tmp_path / "kerbs.parquet"),
            )
        ) as on,
        closing(Judge(schema, park.rule("walk.pace"))) as judge,
    ):
        out = judge.all(record_passes=True)
        assert out.passed == []
        assert [f["found"] for f in on.findings] == [None, []]
        out.findings.extend(on.findings)

    path = tmp_path / "report.parquet"
    pq.write_table(to_arrow(out, geometry=True), path)
    saved = pq.read_table(path)
    assert json.loads(saved.schema.metadata[b"geo"])["columns"]["geometry"]["crs"] == crs
    fast, missing, empty, first, second = saved.to_pylist()
    assert fast["key"] == "walk.pace/3" and fast["geometry"] == struct.pack("<BIdd", 1, 1, 120, 4)
    for row, issue, gap in [(1, missing, first), (2, empty, second)]:
        assert issue["row"] == row and issue["key"] == gap["cause"] == f"schema.required_link/{row}@kerb"
        assert gap["key"] == f"walk.pace/{row}" and gap["reason"] == "schema"
        assert gap["sources"] == issue["sources"] == [{"kind": "walk", "id": str(row), "integer": True}]
        assert issue["geometry"] is None and gap["geometry"] is None


def test_geopandas_round_trip(tmp_path: Path) -> None:
    gp = pytest.importorskip("geopandas")
    pq = pytest.importorskip("pyarrow.parquet")
    s = pytest.importorskip("shapely")
    path = tmp_path / "points.parquet"
    frame = gp.GeoDataFrame({"id": [1, 2]}, geometry=[s.Point(120, 4), s.Point(120.000001, 4)], crs="OGC:CRS84")
    frame.to_parquet(path, index=False, geometry_encoding="geoarrow")
    for points in (frame, pq.read_table(path), pa.table(frame.to_arrow(index=False, geometry_encoding="geoarrow"))):
        with closing(open_map(schema, post=points)), closing(Judge(schema, park.rule("post.clear"))) as judge:
            report = to_arrow(judge.all(), geometry=True)
        pq.write_table(report, path)
        for saved in (gp.GeoDataFrame.from_arrow(report), gp.read_parquet(path)):
            assert saved.crs.equals(frame.crs, ignore_axis_order=True)
            assert list(saved.geometry) == list(frame.geometry)


def test_registered_extension() -> None:
    ga = pytest.importorskip("geoarrow.pyarrow")
    geometry = ga.with_crs(ga.as_geoarrow(["POINT (120 4)"]), "OGC:CRS84")
    data = pa.table({"id": [1], "geometry": geometry})

    class Stream:
        def __arrow_c_stream__(self) -> Any:
            return data.__arrow_c_stream__()

    for source in (data, data.to_reader(), Stream()):
        with closing(open_map(schema, post=source)):
            assert core.place_lat_ndeg(core.place_on(0, 0)) == 4_000_000_000


@pytest.mark.parametrize("without_nanoarrow", [False, True])
def test_batch_with_a_different_registered_crs(monkeypatch: pytest.MonkeyPatch, without_nanoarrow: bool) -> None:
    ga = pytest.importorskip("geoarrow.pyarrow")
    if without_nanoarrow:
        monkeypatch.setitem(sys.modules, "nanoarrow", None)
    geometry = ga.as_geoarrow(["POINT (120 4)"])
    data = pa.table({"id": [1], "geometry": ga.with_crs(geometry, "OGC:CRS84")})
    batch = pa.table({"id": [1], "geometry": ga.with_crs(geometry, "EPSG:3857")})
    reader = pa.RecordBatchReader.from_batches(data.schema, batch.to_batches())
    with pytest.raises(SchemaError, match="post.geometry.*CRS84.*3857"):
        open_map(schema, post=reader)


def test_registered_extension_cannot_hide_projected_field_metadata() -> None:
    class PointType(pa.ExtensionType):  # type: ignore[name-defined, misc]
        def __init__(self) -> None:
            super().__init__(pa.struct([("x", pa.float64()), ("y", pa.float64())]), "geoarrow.point")

        def __arrow_ext_serialize__(self) -> bytes:
            return b'{"crs":"OGC:CRS84"}'

    point_type = PointType()
    points = pa.ExtensionArray.from_storage(point_type, pa.array([(120, 4)], type=point_type.storage_type))
    field = pa.field("geometry", points.type, metadata={"ARROW:extension:metadata": '{"crs":"EPSG:3857"}'})
    data = pa.table([pa.array([1]), points], schema=pa.schema([pa.field("id", pa.int64()), field]))
    with pytest.raises(SchemaError, match="post.geometry.*3857"):
        with closing(open_map(schema, post=data)):
            pass


def test_signed_arrow_ids_include_the_lowest_int64() -> None:
    lowest = -(2**63)
    data = pa.table({"id": pa.array([lowest, 1], type=pa.int64()), "kinds": [[1], [lowest]]})
    with closing(open_map(schema, property=data)):
        links = schema.module.Property.kinds.number
        assert core.id_of(0) == str(lowest)
        assert core.id_of(core.link_at(1, links, 0)) == str(lowest)


def test_polars_through_arrow() -> None:
    pl = pytest.importorskip("polars")
    data = pl.DataFrame({"id": [1], "geometry": [point]})
    with closing(open_map(schema, post=Table(data, crs="OGC:CRS84"))):
        assert core.place_lat_ndeg(core.place_on(0, 0)) == 4_000_000_000


def test_guide_runs_outside_the_checkout(tmp_path: Path) -> None:
    pytest.importorskip("shapely")
    guide = Path("docs/tables.md").read_text(encoding="utf-8")
    for name, text in re.findall(r"^`([^`]+\.(?:toml|py))`\n\n```\w+\n(.*?)```", guide, re.MULTILINE | re.DOTALL):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    posts = guide.split("## Two posts\n", 1)[1].split("\n## ", 1)[0]
    chute = guide.split("## A line with heights\n", 1)[1].split("\n## ", 1)[0]
    post_code = re.findall(r"```python\n(.*?)```", posts, re.DOTALL)
    [chute_code] = re.findall(r"```python\n(.*?)```", chute, re.DOTALL)
    program = "\n".join(
        [
            *post_code[:2],
            'assert [(r["measured"], r["limit_value"]) for r in report.to_pylist()] == [(0, 1500)] * 2',
            chute_code,
            "[finding] = report.to_pylist()",
            'assert (finding["measured"], finding["limit_value"]) == (1801, 700)',
        ]
    )
    subprocess.run([sys.executable, "-c", program], check=True, cwd=tmp_path)


def test_flag_choices_survive_a_table_import_and_export() -> None:
    # A known flag settles the exception even when the other column is null.
    def chute(exit_mm: int) -> bytes:
        return struct.pack(">BII6d", 0, 1002, 2, 0, 0, 1800, 0.00002, 0, exit_mm)

    data = pa.table(
        {
            "id": ["alone", "staff", "rail", "unknown"],
            "geometry": [chute(301), chute(450), chute(451), chute(301)],
            "staffed": [False, True, None, None],
            "has_rail": [False, None, True, False],
        }
    )
    table = Table(data, crs="OGC:CRS84", z="mm", nulls={"staffed": "unknown", "has_rail": "unknown"})
    with closing(open_map(schema, chute=table)), closing(Judge(schema, park.rule("chute.run"))) as judge:
        outcome = judge.all().sorted()
        assert [gap["subjects"][0] for gap in outcome.gaps] == ["unknown"]
        rows = [row for row in to_arrow(outcome).to_pylist() if row["limit_name"]]
        assert [(row["limit_name"], row["limit_value"]) for row in rows] == [("max_end_mm", 300), ("max_end_mm", 450)]
