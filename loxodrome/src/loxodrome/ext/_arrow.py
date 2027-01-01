"""Arrow fields and GeoArrow or GeoParquet storage, including unregistered extensions."""

from __future__ import annotations

import json
import struct
from collections.abc import Iterator
from importlib import import_module
from typing import Any

from loxodrome.rules import SchemaError, Thing
from loxodrome.rules.run import Outcome
from loxodrome.rules.schema import Property

from .tables import Table

try:
    import numpy as np

    from ._positions import SHAPES, Positions, positions, wkb_positions

    pa = import_module("pyarrow")
except ModuleNotFoundError as e:
    raise ImportError("Install loxodrome[arrow] to read or write Arrow tables") from e


def as_table(data: Any, name: str, geometry: str) -> Any:
    """Accept Arrow tables, batches and Arrow stream producers."""
    if not hasattr(data, "__arrow_c_stream__") and hasattr(data, "to_arrow"):
        data = data.to_arrow()
    if isinstance(data, pa.Table):
        return data
    if isinstance(data, pa.RecordBatch):
        return pa.Table.from_batches([data])
    if isinstance(data, pa.RecordBatchReader):
        return _read_batches(data, name, geometry)
    if hasattr(data, "__arrow_c_stream__"):
        # Registered extension types can decode and rewrite the original
        # JSON during import. Inspect this same stream before handing it on.
        capsule = data.__arrow_c_stream__()
        na = _nanoarrow()
        if na is None:
            return pa.RecordBatchReader._import_from_c_capsule(capsule).read_all()
        stream = na.c_array_stream(capsule)
        _declarations(stream.get_schema(), name, geometry)
        return pa.table(stream)
    return pa.table(data)


def _nanoarrow() -> Any:
    try:
        return import_module("nanoarrow")
    except ModuleNotFoundError:
        return None


def _read_batches(reader: Any, name: str, geometry: str) -> Any:
    # A C stream has only one schema. Check batches while they still have their own.
    schema = reader.schema
    declared = _declarations(schema, name, geometry)
    extensions = any(isinstance(field.type, pa.ExtensionType) for field in schema)
    batches = []
    for i, batch in enumerate(reader, 1):
        # Extension types can compare equal even with different CRSs.
        if extensions or not schema.equals(batch.schema, check_metadata=True):
            actual = _declarations(batch.schema, name, geometry)
            for field, key in sorted(declared.keys() | actual.keys()):
                expected = declared.get((field, key))
                found = actual.get((field, key))
                if expected != found:
                    raise SchemaError(
                        f"{field}: reader declares {key.decode(errors='replace')} {_value(expected)}, "
                        f"batch {i} declares {_value(found)}"
                    )
        batches.append(batch)
    return pa.Table.from_batches(batches, schema=schema)


def _value(value: object) -> str:
    if isinstance(value, bytes):
        value = value.decode(errors="replace")
    return repr(value) if value is not None else "nothing"


def _declarations(schema: Any, name: str, geometry: str) -> dict[tuple[str, bytes], object]:
    # A batch may have its own pandas index or bounding box. Only compare
    # declarations that change the interpretation of a column.
    result: dict[tuple[str, bytes], object] = {}

    def spatial(field: str, source: bytes, spec: dict[str, Any]) -> None:
        result[field, source + b".crs"] = spec.get("crs")
        result[field, source + b".edges"] = spec.get("edges", "planar")

    pyarrow = isinstance(schema, pa.Schema)
    metadata = _metadata if pyarrow else _pairs
    where = f"{name}.{geometry}"
    geo = metadata(schema, where).get(b"geo")
    try:
        parquet = json.loads(geo, object_pairs_hook=_distinct)["columns"] if geo is not None else {}
        for column in schema if pyarrow else schema.children:
            field = f"{name}.{column.name}"
            meta = metadata(column, field)
            for key in (b"unit", b"crs", b"ARROW:extension:name"):
                if key in meta:
                    result[field, key] = meta[key]
            if column.name == geometry or column.name in parquet:
                spatial(field, b"geo", parquet.get(column.name, {}))
            if column.name == geometry:
                encoded = meta.get(b"ARROW:extension:metadata")
                spatial(field, b"GeoArrow", json.loads(encoded, object_pairs_hook=_distinct) if encoded else {})
            if pyarrow and isinstance(column.type, pa.ExtensionType):
                result[field, b"extension name"] = column.type.extension_name.encode()
                if column.name == geometry:
                    encoded = column.type.__arrow_ext_serialize__()
                    spatial(field, b"extension", json.loads(encoded, object_pairs_hook=_distinct) if encoded else {})
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise SchemaError(f"{where}: invalid geometry metadata: {e}") from None
    return result


def map_tables(layout: str, snapshot: str) -> dict[str, Any]:
    """Export engine cells. Arrow null alone cannot express both absent and explicitly empty."""
    kinds = json.loads(layout)["kinds"]
    saved = json.loads(snapshot)
    sources = saved["sources"] or {}
    tables = {}
    source_type = pa.struct([("prefix", pa.string()), ("id", pa.string()), ("integer", pa.bool_())])
    for kind in kinds:
        name = kind["name"]
        if name not in saved["rows"]:
            continue
        rows = saved["rows"][name]
        # Later edits can supply values in columns the loader never saw.
        supplied = saved["table_columns"].get(name)
        known = {key for row in rows for key in row}
        fields = [
            p
            for k in kinds
            if k["name"] in (name, *kind["is"])
            for p in k["properties"]
            if not p["reverse_of"]
            and [kind["number"], p["number"]] not in saved["absent"]
            and (supplied is None or p["name"] in supplied or p["name"] in known)
        ]
        ids = [row["id"] for row in rows]
        columns = {"id": pa.array(ids, pa.string())}
        for p in fields:
            key = p["name"]
            columns[key] = pa.array([row.get(key) for row in rows], type=_saved_type(p))
        columns["@known"] = pa.array([[key for key in row if key != "id"] for row in rows], pa.list_(pa.string()))
        columns["@row"] = pa.array([saved["ordinals"].get(key, i) for i, key in enumerate(ids, 1)], pa.int64())
        original: list[tuple[str, str, bool] | None] = []
        for key in ids:
            source = sources.get(key)
            if source is None:
                original.append(None)
            else:
                cut = source["prefix_bytes"]
                original.append((key[:cut], key[cut:], source["integer"]))
        columns["@source"] = pa.array(original, type=source_type)
        omitted = [o for o in saved["omitted"] if o["kind"] == kind["number"]]
        evidence = {
            "covers": saved["covers"],
            "omitted": omitted,
            "failures": {key: saved["failures"][key] for key in ids if key in saved["failures"]},
        }
        tables[name] = pa.table(columns, metadata={"loxodrome": json.dumps(evidence, separators=(",", ":"))})
    return tables


def _saved_type(p: dict[str, Any]) -> Any:
    if p["link"]:
        return pa.list_(pa.string()) if p["link"] == "several" else pa.string()
    xy = pa.list_(pa.int64(), 2)
    xyz = pa.list_(pa.int64(), 3)
    return {
        "point": xy,
        "line": pa.list_(xy),
        "line_z": pa.list_(xyz),
        "line_maybe_z": pa.list_(xyz),
        "polygon": pa.struct([("shell", pa.list_(xy))]),
        "bool": pa.bool_(),
        "float": pa.float64(),
        "str": pa.string(),
    }.get(p["type"], pa.int64())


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
            valid = pa.types.is_integer(t) or pa.types.is_floating(t)
    if not valid:
        raise SchemaError(f"{name}.{key}: unexpected Arrow type {field.type}")
    unit = _metadata(field, f"{name}.{key}").get(b"unit")
    if unit is not None and prop is None:
        raise SchemaError(f"{name}.{key}: an id has no unit")
    try:
        return data[key].to_pylist(), unit.decode() if unit is not None else None
    except UnicodeDecodeError as e:
        raise SchemaError(f"{name}.{key}: invalid UTF-8: {e}") from None


def blocks(data: Any, name: str, size: int) -> Iterator[Any]:
    """Cut one column into tables of `size` rows, with a shorter last one.

    Table.slice walks all chunks before the cut. With a chunk for each row
    that takes time by the square of their number. Here each is read once.
    """
    column = data[name]
    schema = pa.schema([data.schema.field(name)], metadata=data.schema.metadata)
    parts: list[Any] = []
    missing = size
    for chunk in column.iterchunks():
        first = 0
        while first < len(chunk):
            whole = first == 0 and len(chunk) <= missing
            part = chunk if whole else chunk.slice(first, missing)
            first += len(part)
            missing -= len(part)
            parts.append(part)
            if missing == 0:
                yield pa.Table.from_arrays([pa.chunked_array(parts, type=column.type)], schema=schema)
                parts, missing = [], size
    if parts:
        yield pa.Table.from_arrays([pa.chunked_array(parts, type=column.type)], schema=schema)


def geometry(data: Any, kind: type[Thing], table: Table, offset: int = 0) -> Positions:
    """Read geometric meaning from field and schema metadata before looking at storage."""
    array, wkb = storage(data, kind, table)
    if wkb:
        return wkb_positions((v.as_py() for v in array), kind, table, offset)
    a = array.chunk(0) if array.num_chunks == 1 else array.combine_chunks()
    if not a.null_count:
        starts, axes = native_axes(a, kind, table, offset=offset)
        return positions(starts, axes, kind, table, [], offset)
    # A null can still own storage. Discard it before flattening and put
    # back a zero-width range at each original row, including for points.
    valid = a.is_valid().to_numpy(zero_copy_only=False)
    starts, axes = native_axes(a.drop_null(), kind, table, np.flatnonzero(valid), offset)
    offsets = starts[np.r_[0, np.cumsum(valid)]]
    return positions(offsets, axes, kind, table, ~valid, offset)


def storage(data: Any, kind: type[Thing], table: Table) -> tuple[Any, bool]:
    """Check field declarations once, even when recovering individual rows."""
    where = f"{kind.table}.{table.geometry}"
    field = data.schema.field(table.geometry)
    array = data[table.geometry]
    meta = _metadata(field, where)
    extensions = [
        (meta.get(b"ARROW:extension:name", b"").decode(errors="replace"), meta.get(b"ARROW:extension:metadata", b"{}"))
    ]
    if isinstance(field.type, pa.ExtensionType):
        extensions.append((field.type.extension_name, field.type.__arrow_ext_serialize__()))
        array = pa.chunked_array([c.storage for c in array.chunks], type=field.type.storage_type)
    try:
        geo = _metadata(data.schema, where).get(b"geo")
        declared = []
        sources = []
        for ext, encoded in extensions:
            if ext:
                if not ext.startswith("geoarrow."):
                    raise ValueError(f"unknown extension {ext}")
                declared.append(ext.removeprefix("geoarrow."))
            sources.append(json.loads(encoded or b"{}", object_pairs_hook=_distinct))
        if geo is not None:
            parquet = json.loads(geo, object_pairs_hook=_distinct)
            spec = parquet["columns"][table.geometry]
            if not parquet["version"].startswith("1."):
                raise ValueError("expected GeoParquet 1.x")
            encoding = spec["encoding"].lower()
            if encoding not in ("wkb", SHAPES[kind.shape].lower()):
                raise ValueError(f"unexpected GeoParquet encoding {encoding}")
            declared.append(encoding)
            expected = SHAPES[kind.shape] + (" Z" if table.z is not None else "")
            types = spec["geometry_types"]
            if not isinstance(types, list) or any(t != expected for t in types):
                raise ValueError(f"expected {expected} in geometry_types, got {types}, check Z")
            sources.append(spec)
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
        if not (
            pa.types.is_null(array.type)
            or pa.types.is_binary(array.type)
            or pa.types.is_large_binary(array.type)
            or pa.types.is_binary_view(array.type)
        ):
            raise SchemaError(f"{where}: expected binary WKB or declared GeoArrow coordinates")
        return array, True
    if encoding != SHAPES[kind.shape].lower():
        raise SchemaError(f"{where}: expected {SHAPES[kind.shape]}, got {encoding}")
    return array, False


def _metadata(source: Any, where: str) -> dict[bytes, bytes]:
    # Arrow stores pairs. Its dictionary view can lose a second declaration.
    metadata: dict[bytes, bytes] = source.metadata or {}
    if metadata and not source.equals(source.with_metadata(metadata), check_metadata=True):
        na = _nanoarrow()
        if na is not None:
            return _pairs(na.c_schema(source), where)
        # PyArrow can prove that a name was repeated even when it can
        # only show the distinct keys.
        keys = ", ".join(json.dumps(key.decode(errors="replace")) for key in metadata)
        raise SchemaError(f"{where}: Repeated name in Arrow metadata ({keys}). Give each name only once")
    return metadata


def _pairs(source: Any, where: str) -> dict[bytes, bytes]:
    metadata = {}
    for key, value in (source.metadata or {}).items():
        if key in metadata:
            name = json.dumps(key.decode(errors="replace"))
            raise SchemaError(f"{where}: Repeated name {name}. Give each name only once")
        metadata[key] = value
    return metadata


def _distinct(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Repeated name {json.dumps(name)}. Give each name only once")
        result[name] = value
    return result


def _crs(value: Any) -> None:
    if value == "OGC:CRS84":
        return
    proj = import_module("pyproj")
    try:
        crs = proj.CRS.from_user_input(value)
        if crs.to_authority() == ("OGC", "CRS84") and crs.equals(proj.CRS("OGC:CRS84")):
            return
    except proj.exceptions.CRSError:
        pass
    raise ValueError(f"expected WGS84 degrees, got crs {value!r}")


def native_axes(a: Any, kind: type[Thing], table: Table, rows: Any = None, offset: int = 0) -> tuple[Any, list[Any]]:
    """Unpack one native geometry column without quantizing vertices."""
    where = f"{kind.table}.{table.geometry}"

    def source(row: Any) -> Any:
        return offset + (row if rows is None else rows[row])

    def required(values: Any, starts: Any = None) -> None:
        if values.null_count:
            index = values.is_null().index(True).as_py()
            row = index if starts is None else np.searchsorted(starts, index, side="right") - 1
            raise SchemaError(f"{where} row {source(row)}: null geometry or vertex")

    required(a)
    starts = np.arange(len(a) + 1)
    for level in range({"point": 0, "line": 1, "area": 2}[kind.shape], 0, -1):
        if not (pa.types.is_list(a.type) or pa.types.is_large_list(a.type)):
            raise SchemaError(f"{where}: expected a list of vertices or rings")
        offsets = a.offsets.to_numpy()
        starts = offsets - offsets[0]
        if level == 2 and np.any(np.diff(starts) != 1):
            raise SchemaError(f"{where} row {source(np.argmax(np.diff(starts) != 1))}: empty polygon or hole")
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
    # NumPy turns a null double into NaN, which is a valid unmeasured Z.
    # Keep null coordinates invalid in both the strict and recovery readers.
    axes = [(f.fill_null(np.inf) if f.null_count else f).to_numpy(zero_copy_only=False) for f in fields]
    if len(axes) == 1:
        axes = list(axes[0].reshape(len(a), a.type.list_size).T)
    return starts, axes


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
            ("row", integer),
            ("sources", pa.list_(pa.struct([("kind", text), ("id", text), ("integer", pa.bool_())]))),
            ("severity", text),
            ("measured", pa.float64()),
            ("comparison", text),
            ("bound", text),
            ("unit", text),
            ("limit_name", text),
            ("limit_value", integer),
            ("limit_break_at", pa.bool_()),
            ("upper_name", text),
            ("upper_value", integer),
            ("upper_where", pa.map_(text, text)),
            ("limit_certain", pa.bool_()),
            ("limit_alternatives", pa.list_(text)),
            ("limit_where", pa.map_(text, text)),
            ("no_place", pa.bool_()),
            ("lat_ndeg", integer),
            ("lon_ndeg", integer),
            ("shown", pa.list_(point)),
            ("reason", text),
            ("about", text),
            ("cause", text),
            ("count", integer),
        ]
    )
    rows: list[dict[str, Any]] = []
    for item in outcome.findings:
        if "reason" in item:
            rows.append(dict(item, status="finding", **(item["at"] or {})))
            continue
        limit = item["limit"]
        if "certain" not in limit or "alternatives" not in limit:
            raise SchemaError("Run the rules again to include certainty and alternatives for each finding.")
        rows.append(
            dict(
                item,
                status="finding",
                **(item["at"] or {}),
                limit_name=limit["name"],
                comparison=limit.get("comparison"),
                limit_value=limit["value"],
                limit_break_at=limit.get("break_at", False),
                upper_name=limit.get("upper", {}).get("name"),
                upper_value=limit.get("upper", {}).get("value"),
                upper_where=limit.get("upper", {}).get("where"),
                limit_certain=limit["certain"],
                limit_alternatives=limit["alternatives"],
                limit_where=limit["where"],
            )
        )
    for skip in outcome.skipped or []:
        rows.append(dict(skip, status="skip"))
    for gap in outcome.gaps:
        if "subject" in gap or "subjects" not in gap or "key" not in gap:
            raise SchemaError("Run the rules again to give each gap a key and a subjects list.")
        rows.append(dict(gap, status="gap"))
    rows.extend(
        dict(status="not_in_data", rule=rule, about=column, count=n)
        for (rule, column), n in sorted(outcome.not_in_data.items())
    )
    for row in rows:
        if "shown" in row:
            row["shown"] = [dict(name=name, **p) for name, p in row["shown"].items()]
        # A list can mix strings with integers wider than 64 bits.
        if "sources" in row:
            row["sources"] = [
                dict(kind=s["kind"], id=str(s["id"]), integer=isinstance(s["id"], int)) if s else None
                for s in row["sources"]
            ]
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
            if row["status"] == "finding" and row["at"] is not None:
                row["geometry"] = struct.pack("<BIdd", 1, 1, row["lon_ndeg"] / 1e9, row["lat_ndeg"] / 1e9)
    return pa.Table.from_pylist(rows, schema=schema)
