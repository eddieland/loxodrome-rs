"""One conditional read, in the row reader, the packed host and both table loaders.

                           optional geometry              required geometry
null, scalar NaN, omitted  live, None                     schema.geometry
empty or bad XY            schema.geometry                schema.geometry
unknown Z, line_maybe_z    live, missing_height on read   live, missing_height on read
unknown Z, line_z          live, schema.height            live, schema.height

Strict tables refuse schema failures. JSON rows always recover, but a NaN
token is invalid JSON. GeoPandas treats a scalar NaN as null. Packed is
strict only, with one encoding (count zero) for absence, no empty or
floating XY, and i64 minimum for an unknown Z.

B and C are sound, D and E broken. B and D have the cell under test.
C and E keep real coordinates unless the entire column is absent.
"""

import json
import math
from contextlib import closing
from struct import pack
from typing import Any

import pytest
from loxodrome.ext.tables import Table, open_map
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

CRS = "OGC:CRS84"
SHAPES = ["point", "line", "polygon", "line_z", "line_maybe_z"]


@pytest.fixture(scope="module", params=[(s, r) for s in SHAPES for r in (False, True)], ids=lambda p: f"{p[0]}-{p[1]}")
def park(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Use:
    shape, required = request.param
    root = tmp_path_factory.mktemp("parks")
    # In another order pytest makes this park again. Python needs a new name for its kinds.
    folder = root / f"{root.name}_{shape}_{required}"
    rules = folder / "rules"
    rules.mkdir(parents=True)
    survey = 'unit = "mm"\ndatum = "park"' if shape.endswith("_z") else ""
    (folder / "schema.toml").write_text(f"""name = "park"
version = 1
crs = "{CRS}"
[kind.Bench]
about = "A bench."
[kind.Bench.geometry]
holds = "{shape}"
required = {str(required).lower()}
about = "The survey."
{survey}
[kind.Bench.broken]
holds = "yes or no"
about = "Needs repair."
""")
    read = {
        "point": "return Measured(1).at(plan.place())",
        "line": "return Measured(1).at(plan.start())",
        "polygon": "return Measured(1) if plan.square_meters() > 0 else Measured(0)",
    }.get(shape, 'return Measured(1 + round(plan.height_at(plan.start()).count("mm"))).at(plan.start())')
    example = {"point": [0, 0], "line": [[0, 0], [2, 0]], "polygon": {"shell": [[0, 0], [2, 0], [0, 2]]}}.get(
        shape, [[0, 0, 0], [2, 0, 0]]
    )
    (rules / "bench_broken.py").write_text(f'''from {folder.name}.kinds import Bench
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, draw, fails, rule

@rule("bench.broken", version=1, limit=AtMost("max_broken"))
def bench_broken(bench: Bench) -> Measured:
    """Locate a broken bench."""
    if not bench.broken:
        return Measured(0)
    plan = bench.geometry
    if plan is None:
        raise NoVerdict("missing_value", bench)
    {read}

EXAMPLES = [
    Example("Sound", [draw(Bench, "C", geometry={example}, broken=False)]),
    Example("Broken", [draw(Bench, "E", geometry={example}, broken=True)], fails("E", 1, at=(0, 0))),
]
''')
    (rules / "bench_broken.toml").write_text('severity = "warning"\nmax_broken = 0\nwhy = "Repair every bench."\n')
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        patch.syspath_prepend(root)
        return Use(folder)


def _shape(park: Use) -> str:
    return str(json.loads(park.schema.layout)["kinds"][0]["properties"][0]["type"])


def _vertices(shape: str, case: str) -> list[Any]:
    if case == "empty":
        return []
    x = math.nan if case == "nan" else 0
    if shape == "point":
        return [[x, 0]]
    if shape == "polygon":
        return [[0, 0], [10000, x], [0, 10000]]
    if shape.endswith("_z"):
        return [[x, 0, None if case == "height" else 0], [10000, 0, 900]]
    return [[x, 0], [10000, 0]]


def _rows(shape: str, case: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key in "BCDE":
        row: dict[str, Any] = {"id": key, "broken": key in "DE"}
        if case != "omitted" and not (case == "missing" and key in "BD"):
            one = case if key in "BD" else "good"
            v = _vertices(shape, one)
            if one == "null":
                row["geometry"] = None
            elif shape == "polygon":
                row["geometry"] = {"shell": v}
            else:
                row["geometry"] = v[0] if v and shape == "point" else v
        rows.append(row)
    return rows


def _failure(park: Use, case: str) -> str | None:
    if case == "height":
        return "height" if _shape(park) == "line_z" else None
    if case in ("empty", "nan") or park.schema.module.Bench.geometry.required:
        return "geometry"
    return None


def _check(park: Use, case: str, on: Map) -> None:
    with closing(Judge(park.schema, park.rule("bench.broken"))) as judge:
        out = judge.all(record_passes=True).sorted()
    _answers(park, case, on.findings + out.findings, out.gaps, out.passed)


def _answers(park: Use, case: str, findings: list[Any], actual: list[Any], passed: list[str] | None) -> None:
    failure = _failure(park, case)
    affected = "BCDE" if case == "omitted" else "BD"
    expected = {f"schema.{failure}/{key}@geometry": "BCDE".index(key) + 1 for key in affected} if failure else {}
    assert [(f["key"], f["row"]) for f in findings if f["rule"].startswith("schema.")] == list(expected.items())
    gaps = affected if failure == "geometry" else ("DE" if case == "omitted" else "D")
    assert passed == [f"bench.broken/{key}" for key in "BC" if key not in gaps]
    repairs = [f for f in findings if f["rule"] == "bench.broken"]
    assert [f["key"] for f in repairs] == [f"bench.broken/{key}" for key in "DE" if key not in gaps]
    for repair in repairs:
        assert repair["at"] == {"lat_ndeg": 0, "lon_ndeg": 0}
    assert [g["key"] for g in actual] == [f"bench.broken/{key}" for key in gaps]
    for gap, key in zip(actual, gaps):
        if failure:
            assert gap["reason"] == "schema" and gap["cause"] == f"schema.{failure}/{key}@geometry"
        else:
            assert gap["reason"] == ("missing_height" if case == "height" else "missing_value")
            assert not gap.get("cause")


def _cases(shape: str) -> list[str]:
    cases = ["null", "omitted", "empty", "nan"]
    if shape.endswith("_z"):
        cases.append("height")
    return cases


def test_rows(park: Use) -> None:
    shape = _shape(park)
    for case in [*_cases(shape), "missing"]:
        rows = {"crs": CRS, "bench": _rows(shape, case)}
        for data in (rows, json.dumps(rows)):
            if case == "nan":
                with pytest.raises(SchemaError, match="NaN"):
                    Map.of_rows(park.schema, data)
            else:
                with closing(Map.of_rows(park.schema, data)) as on:
                    _check(park, case, on)


def _wkb(shape: str, value: Any) -> bytes | None:
    # GEOS before 3.12 can drop the entire Z dimension while writing a
    # line whose first observation is NaN. Test the actual source bytes.
    if value is None:
        return None
    if shape == "point":
        return pack("<BIdd", 1, 1, *(value or (math.nan, math.nan)))
    if shape == "polygon":
        header = pack("<BII", 1, 3, int(bool(value)))
        if not value:
            return header
    else:
        header = pack("<BI", 1, 1002 if shape.endswith("_z") else 2)
    return header + pack("<I", len(value)) + b"".join(pack("<d", n) for vertex in value for n in vertex)


def _table(shape: str, case: str, route: str) -> Table:
    np = pytest.importorskip("numpy")
    data: Any = {"id": list("BCDE"), "broken": [False, False, True, True]}
    values: list[Any] = []
    for key in data["id"]:
        one = case if key in "BD" else "good"
        vertices = _vertices(shape, one)
        points = [(x / 1e9, y / 1e9, *(math.nan if z is None else z for z in zs)) for x, y, *zs in vertices]
        if shape == "polygon":
            points += points[:1]
        values.append(None if one == "null" else points[0] if shape == "point" and points else points)
    z = shape.endswith("_z")
    if route in ("shapely", "geopandas"):
        s = pytest.importorskip("shapely")
        make = {"point": s.Point, "polygon": s.Polygon}.get(shape, s.LineString)
        with np.errstate(invalid="ignore"):
            values = [None if v is None else make(v) if v else make() for v in values]
    if case != "omitted":
        data["geometry"] = values
    if route == "geopandas":
        pytest.importorskip("pyarrow")
        gp = pytest.importorskip("geopandas")
        data = gp.GeoDataFrame(data)
    elif route in ("wkb", "native", "stream", "c_stream"):
        pa = pytest.importorskip("pyarrow")
        if case == "omitted":
            data = pa.table(data)
        elif route == "wkb":
            data["geometry"] = [_wkb(shape, v) for v in values]
            data = pa.table(data)
        else:
            xy = pa.struct([(axis, pa.float64()) for axis in ("xyz" if z else "xy")])
            encoding = {"point": "point", "polygon": "polygon"}.get(shape, "linestring")
            if shape == "polygon":
                values = [[v] if v else v for v in values]
                xy = pa.list_(pa.list_(xy))
            elif shape == "point":
                values = [(math.nan, math.nan) if v == [] else v for v in values]
            else:
                xy = pa.list_(xy)
            field = pa.field("geometry", xy, metadata={"ARROW:extension:name": f"geoarrow.{encoding}"})
            del data["geometry"]
            data = pa.table(data).append_column(field, pa.array(values, type=xy))
        if route == "stream":
            data = data.to_reader(max_chunksize=2)
        elif route == "c_stream":
            reader = data.to_reader(max_chunksize=2)

            class Stream:
                def __arrow_c_stream__(self) -> Any:
                    return reader.__arrow_c_stream__()

            data = Stream()
    return Table(data, crs=CRS, z="mm" if z and case != "omitted" else None)


@pytest.mark.parametrize("route", ["coordinates", "shapely", "wkb", "native", "stream", "c_stream", "geopandas"])
@pytest.mark.parametrize("recover", [False, True])
def test_tables(park: Use, recover: bool, route: str) -> None:
    shape = _shape(park)
    for case in _cases(shape):
        table = _table(shape, case, route)
        if not recover and _failure(park, case):
            reason = "schema.geometry/B@geometry" if case in ("null", "omitted") else "bench.geometry"
            with pytest.raises(SchemaError, match=reason) as error:
                open_map(park.schema, recover=recover, bench=table)
            if case in ("null", "omitted"):
                assert "has null for geometry" in str(error)
                assert "[]" not in str(error)
        else:
            with closing(open_map(park.schema, recover=recover, bench=table)) as on:
                _check(park, case, on)


def test_native_rows_and_packed(park: Use, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(park.folder.parent)
    shape = _shape(park)
    layout = park.folder / "schema.json"
    layout.write_text(park.schema.layout)
    rule = park.rule("bench.broken")
    said = park.folder / "rule.json"
    said.write_text(rule.said(park.schema))
    module = park.folder / "rule.wasm"
    assert core.command("compile", [str(rule.file), str(said), str(module), "1"]) == 0
    for case in [*_cases(shape), "missing"]:
        rows = park.folder / "map.json"
        rows.write_text(json.dumps({"crs": CRS, "bench": _rows(shape, case)}))
        report = json.loads(core.judge_files([str(layout), str(rows), str(module)], {}, True))
        assert not report["stopped"]
        if case == "nan":
            assert report["problems"][0]["fatal"] and not report["passed"]
            continue
        assert not report["problems"]
        _answers(park, case, report["findings"], report["gaps"], report["passed"])
        if case not in ("null", "height"):
            continue
        frame = bytearray([0])
        for key in "BCDE":
            vertices = [] if key in "BD" and case == "null" else _vertices(shape, case if key in "BD" else "good")
            frame += pack("<I", 1) + key.encode() + pack("<I", len(vertices))
            for vertex in vertices:
                frame += pack("<qq", *vertex[:2])
                if len(vertex) == 3:
                    frame += pack("<q", -(2**63) if vertex[2] is None else vertex[2] * 1000)
            frame += pack("<Bd", 2, key in "DE")
        path = park.folder / "map.lox"
        path.write_bytes(
            b"LOXROW1\n" + json.loads(park.schema.layout)["digest"].encode() + pack("<I", len(frame)) + frame + bytes(4)
        )
        report = json.loads(core.judge_files(["--packed", str(layout), str(path), str(module)], {}, True))
        assert not report["stopped"]
        if _failure(park, case):
            assert report["problems"][0]["fatal"] and not report["passed"]
            if case == "null":
                assert "schema.geometry/B@geometry" in report["problems"][0]["text"]
        else:
            assert not report["problems"]
            _answers(park, case, report["findings"], report["gaps"], report["passed"])


@pytest.mark.parametrize("recover", [False, True])
@pytest.mark.parametrize("source", ["omitted", "nan", "null", "arrow"])
def test_whole_column_and_policy(park: Use, recover: bool, source: str) -> None:
    data: Any = {"id": list("BCDE"), "broken": [False, False, True, True]}
    if source == "omitted":
        table = Table(data)
    else:
        np = pytest.importorskip("numpy")
        key = "geometry" if source == "null" else "site"
        data[key] = [math.nan, np.float32("nan")] * 2 if source == "nan" else [None] * 4
        if source == "arrow":
            data = pytest.importorskip("pyarrow").table(data)
        table = Table(data, geometry=key, crs=CRS, nulls={key: "unknown"})
        with pytest.raises(SchemaError, match=f"bench.{key}.*unknown"):
            open_map(park.schema, bench=Table(data, geometry=key, crs=CRS, nulls={key: "none"}), recover=recover)
    if not recover and park.schema.module.Bench.geometry.required:
        with pytest.raises(SchemaError, match="schema.geometry/B@geometry"):
            open_map(park.schema, bench=table)
        return
    with closing(open_map(park.schema, bench=table, recover=recover)) as on:
        _check(park, "omitted", on)
        run = core.Kept.capture(park.schema.layout, "", "", True, [], None)
        assert run.snapshot is not None
        columns = json.loads(run.snapshot)["table_columns"]["bench"]
        assert ("geometry" in columns) == (source != "omitted")
