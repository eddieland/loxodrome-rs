"""Arrow fields and GeoArrow or GeoParquet storage, including unregistered extensions."""

from __future__ import annotations

import json
import struct
from importlib import import_module
from typing import Any

from loxodrome.rules import SchemaError, Thing
from loxodrome.rules.run import Outcome
from loxodrome.rules.schema import Property

from .tables import Table

try:
    import numpy as np

    from ._positions import SHAPES, Positions, conversion_hint, positions, wkb_positions

    pa = import_module("pyarrow")
except ModuleNotFoundError as e:
    raise ImportError("Install loxodrome[arrow] to read or write Arrow tables") from e


def as_table(data: Any) -> Any:
    """Accept Arrow tables, batches and Arrow stream producers."""
    if isinstance(data, pa.Table):
        return data
    if isinstance(data, pa.RecordBatch):
        return pa.Table.from_batches([data])
    if hasattr(data, "to_arrow"):
        data = data.to_arrow()
    return pa.table(data)


def _text(t: Any) -> bool:
    return bool(
        pa.types.is_string(t) or pa.types.is_large_string(t) or getattr(pa.types, "is_string_view", lambda t: False)(t)
    )


def column(data: Any, name: str, key: str, prop: Property | None) -> tuple[list[Any], str | None]:
    """Validate storage even if no row has a value. Decode each chunk with its own dictionary."""
    field = data.schema.field(key)
    t = field.type
    if pa.types.is_dictionary(t):
        t = t.value_type
    valid = True
    if not pa.types.is_null(t):
        if prop is None or prop.links:
            if prop and prop.several:
                valid = pa.types.is_list(t) or pa.types.is_large_list(t) or pa.types.is_fixed_size_list(t)
                if valid:
                    t = t.value_type
                    if pa.types.is_dictionary(t):
                        t = t.value_type
            valid = valid and (_text(t) or pa.types.is_integer(t) or pa.types.is_null(t))
        elif prop.type is bool:
            valid = pa.types.is_boolean(t)
        elif prop.type is str:
            valid = _text(t)
        else:
            valid = pa.types.is_integer(t) or (prop.type is not int and pa.types.is_floating(t))
    if not valid:
        raise SchemaError(f"{name}.{key}: unexpected Arrow type {field.type}")
    unit = (field.metadata or {}).get(b"unit")
    if unit is not None and prop is None:
        raise SchemaError(f"{name}.{key}: an id has no unit")
    try:
        return data[key].to_pylist(), unit.decode() if unit is not None else None
    except UnicodeDecodeError as e:
        raise SchemaError(f"{name}.{key}: invalid UTF-8: {e}") from None


def geometry(data: Any, kind: type[Thing], table: Table) -> Positions:
    """Read geometric meaning from field and schema metadata before looking at storage."""
    encoding, array = _storage(data, kind.table, table, SHAPES[kind.shape])
    if encoding == "wkb":
        return wkb_positions((v.as_py() for v in array), kind, table)
    return _native(array.combine_chunks(), kind, table)


def _storage(data: Any, name: str, table: Table, shape: str) -> tuple[str, Any]:
    where = f"{name}.{table.geometry}"
    field = data.schema.field(table.geometry)
    array = data[table.geometry]
    meta = field.metadata or {}
    extensions = [
        (meta.get(b"ARROW:extension:name", b"").decode(errors="replace"), meta.get(b"ARROW:extension:metadata", b"{}"))
    ]
    if isinstance(field.type, pa.ExtensionType):
        extensions.append((field.type.extension_name, field.type.__arrow_ext_serialize__()))
        array = pa.chunked_array([c.storage for c in array.chunks], type=field.type.storage_type)
    try:
        geo = (data.schema.metadata or {}).get(b"geo")
        declared = []
        sources = []
        for ext, encoded in extensions:
            if ext:
                if not ext.startswith("geoarrow."):
                    raise ValueError(f"unknown extension {ext}")
                declared.append(ext.removeprefix("geoarrow."))
            sources.append(json.loads(encoded or b"{}"))
        if geo is not None:
            parquet = json.loads(geo)
            spec = parquet["columns"][table.geometry]
            if not parquet["version"].startswith("1."):
                raise ValueError("expected GeoParquet 1.x")
            encoding = spec["encoding"].lower()
            if encoding not in ("wkb", shape.lower()):
                raise ValueError(f"unexpected GeoParquet encoding {encoding}")
            declared.append(encoding)
            expected = shape + (" Z" if table.z is not None else "")
            types = spec["geometry_types"]
            if not isinstance(types, list) or any(t != expected for t in types):
                raise ValueError(f"expected {expected} in geometry_types, got {types}, check Z")
            sources.append(spec)
            if "crs" not in spec:
                spec["crs"] = "OGC:CRS84"
        for source in sources:
            if source.get("edges", "planar") != "planar":
                raise ValueError("only planar edges are supported")
            if source.get("crs") is not None:
                _crs(source["crs"])
        if table.crs is not None:
            _crs(table.crs)
        elif not any(s.get("crs") is not None for s in sources):
            raise ValueError("unknown crs, declare crs='OGC:CRS84' for WGS84 longitude and latitude")
        if len(set(declared)) > 1:
            raise ValueError("conflicting geometry encodings")
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise SchemaError(f"{where}: invalid geometry metadata: {e}") from None
    encoding = declared[0] if declared else "wkb"
    if encoding == "wkb":
        if not (pa.types.is_binary(array.type) or pa.types.is_large_binary(array.type)):
            raise SchemaError(f"{where}: expected binary WKB or declared GeoArrow coordinates")
    elif encoding != shape.lower():
        raise SchemaError(f"{where}: expected {shape}, got {encoding}")
    return encoding, array


def drawing_parts(data: Any, name: str, table: Table, polygon: bool) -> list[Any]:
    """Preserve both list levels on the way to the engine's XY geometry cells."""
    encoding, array = _storage(data, name, table, "Polygon" if polygon else "MultiLineString")
    if encoding == "wkb":
        try:
            return [_parts_wkb(v.as_py(), polygon) for v in array]
        except (ValueError, TypeError, struct.error) as exc:
            raise SchemaError(f"{name}.{table.geometry}: invalid WKB: {exc}") from None
    a = array.combine_chunks()
    for _ in range(2):
        if a.null_count or not (pa.types.is_list(a.type) or pa.types.is_large_list(a.type)):
            raise SchemaError("expected non-null lists of parts and vertices")
        a = a.flatten()
    xy = pa.struct([("x", pa.float64()), ("y", pa.float64())])
    if a.null_count or a.type != xy or any(col.null_count for col in a.flatten()):
        raise SchemaError("expected GeoArrow struct vertices with non-null x and y doubles")
    return [[[[p["x"], p["y"]] for p in part] for part in row] for row in array.to_pylist()]


def _parts_wkb(raw: bytes, polygon: bool) -> list[Any]:
    offset = 0

    def header(want: int) -> str:
        nonlocal offset
        flag = struct.unpack_from("B", raw, offset)[0]
        order = "<" if flag else ">"
        if flag > 1 or struct.unpack_from(order + "I", raw, offset + 1)[0] != want:
            raise ValueError("expected XY polygon or multipart line without M, Z or SRID")
        offset += 5
        return order

    def count(order: str) -> int:
        nonlocal offset
        n = int(struct.unpack_from(order + "I", raw, offset)[0])
        offset += 4
        return n

    order = header(3 if polygon else 5)
    parts = []
    for _ in range(count(order)):
        local = order if polygon else header(2)
        n = count(local)
        end = offset + n * 16
        if end > len(raw):
            raise ValueError("short part")
        parts.append(list(struct.iter_unpack(local + "dd", memoryview(raw)[offset:end])))
        offset = end
    if offset != len(raw):
        raise ValueError("trailing bytes")
    return parts


def _crs(value: Any) -> None:
    if value in ("OGC:CRS84", "EPSG:4326", 4326):
        return
    proj = import_module("pyproj")
    try:
        crs = proj.CRS.from_user_input(value)
        if crs.is_projected:
            raise ValueError(conversion_hint(f"crs {crs.to_string()}"))
        if crs.equals(proj.CRS("OGC:CRS84"), ignore_axis_order=True):
            return
    except proj.exceptions.CRSError:
        pass
    raise ValueError(f"expected WGS84 degrees, got crs {value!r}")


def _native(a: Any, kind: type[Thing], table: Table) -> Positions:
    where = f"{kind.table}.{table.geometry}"

    def required(values: Any, starts: Any = None) -> None:
        if values.null_count:
            index = values.is_null().index(True).as_py()
            row = index if starts is None else np.searchsorted(starts, index, side="right") - 1
            raise SchemaError(f"{where} row {row}: null geometry or vertex")

    required(a)
    starts = np.arange(len(a) + 1)
    for level in range({"point": 0, "line": 1, "area": 2}[kind.shape], 0, -1):
        if not (pa.types.is_list(a.type) or pa.types.is_large_list(a.type)):
            raise SchemaError(f"{where}: expected a list of vertices or rings")
        offsets = a.offsets.to_numpy()
        starts = offsets - offsets[0]
        if level == 2 and np.any(np.diff(starts) != 1):
            raise SchemaError(f"{where} row {np.argmax(np.diff(starts) != 1)}: empty polygon or hole")
        a = a.flatten()
        required(a, starts)
    if pa.types.is_struct(a.type) and [field.name for field in a.type] in (["x", "y"], ["x", "y", "z"]):
        fields = a.flatten()
    elif (
        pa.types.is_fixed_size_list(a.type)
        and a.type.list_size in (2, 3)
        and a.type.value_field.name == ("xy" if a.type.list_size == 2 else "xyz")
    ):
        fields = [a.flatten()]
    else:
        raise SchemaError(f"{where}: expected GeoArrow XY or XYZ coordinates")
    if any(not pa.types.is_float64(f.type) for f in fields):
        raise SchemaError(f"{where}: coordinates must be doubles")
    axes = [f.to_numpy(zero_copy_only=False) for f in fields]
    if len(axes) == 1:
        axes = list(axes[0].reshape(len(a), a.type.list_size).T)
    return positions(starts, axes, kind, table)


def report(outcome: Outcome, geometry: bool) -> Any:
    """Keep a stable schema even if every rule passed."""
    text, integer = pa.string(), pa.int64()
    point = pa.struct([("name", text), ("lat_ndeg", integer), ("lon_ndeg", integer)])
    schema = pa.schema(
        [
            ("status", text),
            ("rule", text),
            ("version", integer),
            ("key", text),
            ("subjects", pa.list_(text)),
            ("severity", text),
            ("measured", integer),
            ("unit", text),
            ("limit_name", text),
            ("limit_value", integer),
            ("limit_where", pa.map_(text, text)),
            ("lat_ndeg", integer),
            ("lon_ndeg", integer),
            ("shown", pa.list_(point)),
            ("subject", text),
            ("reason", text),
            ("about", text),
            ("count", integer),
        ]
    )
    rows: list[dict[str, Any]] = []
    for item in outcome.findings:
        limit = item["limit"]
        shown = [dict(name=name, **p) for name, p in item["shown"].items()]
        rows.append(
            dict(
                item,
                status="finding",
                **item["at"],
                shown=shown,
                limit_name=limit["name"],
                limit_value=limit["value"],
                limit_where=limit["where"],
            )
        )
    rows.extend(dict(gap, status="gap") for gap in outcome.gaps)
    rows.extend(
        dict(status="not_in_data", rule=rule, about=column, count=n)
        for (rule, column), n in sorted(outcome.not_in_data.items())
    )
    if geometry:
        crs = import_module("pyproj").CRS("OGC:CRS84").to_json_dict()
        field = pa.field(
            "geometry",
            pa.binary(),
            metadata={
                "ARROW:extension:name": "geoarrow.wkb",
                "ARROW:extension:metadata": json.dumps({"crs": crs, "crs_type": "projjson"}),
            },
        )
        geo = {
            "version": "1.1.0",
            "primary_column": "geometry",
            "columns": {"geometry": {"encoding": "WKB", "geometry_types": ["Point"], "crs": crs}},
        }
        schema = schema.append(field).with_metadata({"geo": json.dumps(geo)})
        for row in rows:
            if row["status"] == "finding":
                row["geometry"] = struct.pack("<BIdd", 1, 1, row["lon_ndeg"] / 1e9, row["lat_ndeg"] / 1e9)
    return pa.Table.from_pylist(rows, schema=schema)
