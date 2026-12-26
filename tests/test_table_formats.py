"""Ownership of coordinates and nulls through Arrow, with and without extension registration."""

import json
import struct
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.ext.tables import Table, open_map, to_arrow
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge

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
            "ARROW:extension:metadata": json.dumps({"crs": "EPSG:4326", **metadata}),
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
        open_map(schema, post=Table(_native("point", points, crs="EPSG:3857"), crs=4326))
    with pytest.raises(SchemaError, match="post.geometry.*edges"):
        open_map(schema, post=_native("point", points, edges="spherical"))


def test_interleaved_and_big_endian_heights() -> None:
    xyz = pa.list_(pa.field("xyz", pa.float64(), nullable=False), 3)
    coords = [(1.0, 1.0, -0.0005), (1.000001, 1.0, 0.0005)]
    lines = pa.array([coords], type=pa.list_(pa.field("vertices", xyz, nullable=False)))
    wkb = struct.pack(">BII6d", 0, 1002, 2, *coords[0], *coords[1])
    for data in [
        _native("linestring", lines),
        pa.table({"id": [0], "geometry": pa.array([wkb], type=pa.large_binary())}),
    ]:
        with closing(open_map(schema, chute=Table(data, crs=4326, z="m"))):
            assert [core.place_height(core.place_on(0, i)) for i in (0, 1)] == [-1000, 1000]
    bad = pa.array([coords, [coords[0], (1.0, 1.0, None)]], type=lines.type)
    with pytest.raises(SchemaError, match="chute.geometry row 2.*height"):
        open_map(schema, chute=Table(_native("linestring", pa.chunked_array([lines, bad])), z="m"))


def test_geoparquet_default_crs_differs_from_null() -> None:
    def data(**spec: Any) -> Any:
        geo = {
            "version": "1.1.0",
            "primary_column": "loc",
            "columns": {"loc": {"encoding": "WKB", "geometry_types": ["Point"], **spec}},
        }
        return pa.table({"code": [1], "loc": [point]}).replace_schema_metadata({"geo": json.dumps(geo)})

    with closing(open_map(schema, post=Table(data(), id="code", geometry="loc"))):
        assert core.place_lon_ndeg(core.place_on(0, 0)) == 120_000_000_000
    with pytest.raises(SchemaError, match="post.loc.*crs"):
        open_map(schema, post=Table(data(crs=None), id="code", geometry="loc"))
    with pytest.raises(SchemaError, match="post.loc.*encoding"):
        open_map(schema, post=Table(data(encoding="polygon"), id="code", geometry="loc"))


@pytest.mark.parametrize("bad", [None, b"", point[:-1], point + b"!", struct.pack("<BIddd", 1, 2001, 1, 2, 3)])
def test_invalid_wkb(bad: bytes | None) -> None:
    with pytest.raises(SchemaError, match="post.geometry row 1.*WKB"):
        open_map(schema, post=Table(pa.table({"id": [1, 2], "geometry": [point, bad]}), crs=4326))


def test_check_empty_types_and_link_lists() -> None:
    with pytest.raises(SchemaError, match="corner.id.*type"):
        open_map(schema, corner=pa.table({"id": pa.array([], type=pa.float64())}))
    with pytest.raises(SchemaError, match="property.kinds row 1 link 1"):
        open_map(schema, property=pa.table({"id": [1, 2], "kinds": [[], [1, None]]}))
    with pytest.raises(SchemaError, match="post.carries.*reverse"):
        open_map(schema, post=Table(pa.table({"id": [1], "geometry": [point], "carries": [[]]}), crs=4326))
    with pytest.raises(SchemaError, match="post.age_group row 1"):
        open_map(
            schema,
            post=Table(pa.table({"id": [1, 2], "geometry": [point, point], "age_group": ["all", "bogus"]}), crs=4326),
        )


def test_geopandas_round_trip(tmp_path: Path) -> None:
    gp = pytest.importorskip("geopandas")
    pq = pytest.importorskip("pyarrow.parquet")
    s = pytest.importorskip("shapely")
    path = tmp_path / "points.parquet"
    frame = gp.GeoDataFrame({"id": [1, 2]}, geometry=[s.Point(120, 4), s.Point(120.000001, 4)], crs=4326)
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
    geometry = ga.with_crs(ga.as_geoarrow(["POINT (120 4)"]), "EPSG:4326")
    with closing(open_map(schema, post=pa.table({"id": [1], "geometry": geometry}))):
        assert core.place_lat_ndeg(core.place_on(0, 0)) == 4_000_000_000


def test_polars_through_arrow() -> None:
    pl = pytest.importorskip("polars")
    data = pl.DataFrame({"id": [1], "geometry": [point]})
    with closing(open_map(schema, post=Table(data, crs=4326))):
        assert core.place_lat_ndeg(core.place_on(0, 0)) == 4_000_000_000
