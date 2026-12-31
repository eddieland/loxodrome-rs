"""Open one table per kind, outside the language of rules."""

from __future__ import annotations

import math
import re
import sys
from collections.abc import Iterable, Mapping, Set
from dataclasses import KW_ONLY, dataclass, field, replace
from numbers import Integral
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, overload

from loxodrome.rules import Quantity, Schema, SchemaError, Thing
from loxodrome.rules.drawing import Geometry
from loxodrome.rules.errors import unique_names
from loxodrome.rules.quantities import whole
from loxodrome.rules.run import Covers, Map, Outcome
from loxodrome.rules.schema import Property

if TYPE_CHECKING:
    from ._positions import Positions

__all__ = ["Table", "open_map", "to_arrow", "kept_to_arrow"]


@dataclass(frozen=True)
class Table:
    """Describe one kind of row for `open_map`.

    :param data: Arrow table, record batch or mapping of equal-length Python
        columns. Python geometry columns can contain Shapely objects
        or coordinates. Give one pair for a point, a sequence of positions
        for a line or one closed ring for a polygon.
    :param id: Source column with unique ids. Integers become decimal text.
    :param prefix: Text to prepend to ids. Links use the target table's prefix.
    :param geometry: Source column holding the drawing.
    :param crs: Supply `"OGC:CRS84"` for unlabelled longitude, latitude degrees.
        Labelling coordinates does no conversion.
    :param z: Height unit for XYZ. Give `"m"` or `"mm"`. Use NaN at an
        unmeasured vertex of a line with optional heights. A line_z
        needs a finite height at every vertex.
    :param nulls: For each nullable source column give `"unknown"` for a
        missing observation or `"none"` for a known absence where allowed.
        Geometry nulls always mean "unknown". Other columns containing
        nulls need an explicit policy.
    :param units: Map source names to units. A suffix or Arrow metadata
        can supply the unit. Declarations must agree.

    Validation runs when the map opens. A bad declaration raises SchemaError
    even when recovering rows.
    """

    data: Any
    _: KW_ONLY
    id: str = "id"
    prefix: str = ""
    geometry: str = "geometry"
    crs: str | int | None = None
    z: Literal["m", "mm"] | None = None
    nulls: Mapping[str, Literal["none", "unknown"]] = field(default_factory=dict)
    units: Mapping[str, str] = field(default_factory=dict)


@overload
def open_map(schema: Schema, *, recover: bool | Table = False, **tables: Table) -> Map: ...


@overload
def open_map(schema: Schema, *, covers: Covers | None = None, **tables: Any) -> Map: ...


def open_map(schema: Schema, **tables: Any) -> Map:
    """Open a checked map. Each keyword names a concrete table in the schema.

    Give a Table or raw columns. Omission means coverage is unknown. Give
    a table with empty columns to assert there are no rows. Use `covers`
    for a window in integer longitude, latitude nanodegrees.

    By default an invalid row raises SchemaError. With `recover=True`, the
    JSON reader can retain usable rows. Read `Map.findings` once for
    schema findings with one-based source rows. Invalid declarations still
    raise SchemaError. Close the map after use with `contextlib.closing`.
    """
    covers = tables.pop("covers", None)
    kinds = {k.table: k for k in schema.kinds}
    batches = []
    drawings: list[Any] = []
    # A table named recover remains a table. A flag cannot be table data.
    recover = tables.pop("recover") if isinstance(tables.get("recover"), bool) else False
    rows: dict[str, Any] | None = {"crs": "OGC:CRS84", "units": {}} if recover else None
    seen: dict[str, type[Thing]] = {}
    for name, data in sorted(tables.items()):
        if name not in kinds:
            raise SchemaError(f"{name}: expected a table of {', '.join(kinds)}")
        table = data if isinstance(data, Table) else Table(data)
        batches.append(_read(schema, kinds[name], table, seen, rows, drawings=drawings))
    prefixed = any(batch.table.prefix for batch in batches)
    if prefixed:
        _connect(schema, batches, seen, rows, covers)
    del seen

    # A later table can still refuse an id or a column. Only convert
    # coordinates after every strict table has passed those checks.
    def draw(index: int, start: int = 0, count: int | None = None) -> Positions | None:
        data = drawings[index]
        if data is None:
            return None
        if count is not None:
            data = data.slice(start, count)
        return _positions_of(batches[index], data, start, count)

    if covers is not None:
        if rows is None:
            rows = {"crs": "OGC:CRS84"}
        rows["covers"] = covers
    result = Map._from_tables(schema, batches, rows, recover, draw)
    if isinstance(result, Map):
        return result
    target = next(iter(result["subjects"]), None)
    for batch in batches:
        if target in batch.ids:
            col = batch.names.get(result["property"], batch.table.geometry)
            where = f"{batch.kind.table}.{col} row {batch.ids.index(target)} ({target})"
            raise SchemaError(f"{where}: {result['key']} {result['detail']}")
    raise SchemaError(result["detail"])


def to_arrow(outcome: Outcome, *, geometry: bool = False) -> Any:
    """Findings, gaps and counts for absent data as one Arrow table.

    Findings and gaps share key and subjects. A finding carries limit_certain
    and limit_alternatives. Table sources give the original kind, id text
    and whether the id was an integer. Counts have neither a key nor subjects.
    Set geometry for a GeoArrow WKB point per finding and GeoParquet metadata.
    A gap has no known place. Its geometry is null.
    """
    from ._arrow import report

    return report(outcome, geometry)


def kept_to_arrow(path: Path | str) -> dict[str, Any]:
    """One Arrow table per supplied kind in a kept map. No modules are run.

    Geometry is integer nanodegrees with optional integer micrometres.
    @known lists the supplied cells, @row and @source identify the original
    occurrence. Read the loxodrome schema metadata for coverage and rejections.
    A refused map raises SchemaError.
    """
    from loxodrome.rules.keep import open_run

    from ._arrow import map_tables

    run = open_run(Path(path))
    snapshot = run.snapshot
    if snapshot is None:
        raise SchemaError("A refused map has no loaded tables.")
    try:
        return map_tables(run.schema, snapshot)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError) as wrong:
        raise SchemaError(f"Cannot export the kept map. {wrong}") from None


@dataclass
class _Batch:
    table: Table
    kind: type[Thing]
    ids: list[str]
    prefix_bytes: int
    integer_ids: list[bool]
    positions: Positions | None
    number: int
    chunk_rows: int | None = None
    names: dict[str, str] = field(default_factory=dict)
    units: dict[str, str] = field(default_factory=dict)
    numbers: list[tuple[int, list[float]]] = field(default_factory=list)
    texts: list[tuple[int, list[str | None], set[int]]] = field(default_factory=list)
    links: list[tuple[int, list[list[str] | None]]] = field(default_factory=list)


def _connect(
    schema: Schema,
    batches: list[_Batch],
    seen: dict[str, type[Thing]],
    recovered: dict[str, Any] | None,
    covers: Covers | None,
) -> None:
    """Resolve source ids only after every concrete target table is known."""
    for batch in batches:
        for number, rows in batch.links:
            prop = schema.properties[number]
            assert issubclass(prop.type, Thing)
            targets = [other for other in batches if issubclass(other.kind, prop.type)]
            incomplete = len(targets) < len(schema.below(prop.type))
            for i, row in enumerate(rows):
                if not row:
                    continue
                for j, value in enumerate(row):
                    matches = [
                        other.table.prefix + value
                        for other in targets
                        if seen.get(other.table.prefix + value) is other.kind
                    ]
                    if not matches and (incomplete or recovered is not None or covers is not None):
                        # A missing id can still have an unambiguous namespace.
                        prefixes = {other.table.prefix for other in targets}
                        if len(prefixes) <= 1:
                            matches = [next(iter(prefixes), "") + value]
                    if len(matches) != 1:
                        where = f"{batch.kind.table}.{batch.names[prop.name]} row {i} link {j}"
                        if matches:
                            raise SchemaError(f"{where}: ambiguous id {value!r} could mean {', '.join(matches)}")
                        raise SchemaError(f"{where}: missing {prop.type.table} with source id {value!r}")
                    row[j] = matches[0]
                if recovered is not None:
                    recovered[batch.kind.table][i][prop.name] = row if prop.several else row[0]
        if recovered is not None:
            # Only source metadata goes to the native column adapter.
            batch.links.clear()


def _read(
    schema: Schema,
    kind: type[Thing],
    table: Table,
    seen: dict[str, type[Thing]],
    rows: dict[str, Any] | None,
    *,
    drawings: list[Any] | None = None,
) -> _Batch:
    name = kind.table
    if not isinstance(table.prefix, str) or not re.fullmatch("[!-~]{0,63}", table.prefix):
        raise SchemaError(f"{name}: prefix must be 0 to 63 printable ASCII characters without spaces")
    drawing = next((p for p in schema.of(kind) if issubclass(p.type, Geometry)), None)
    table = replace(table, units=unique_names(table.units, SchemaError), nulls=unique_names(table.nulls, SchemaError))
    data = table.data
    arrow = not isinstance(data, Mapping)
    gp = sys.modules.get("geopandas")
    geoframe = gp is not None and isinstance(data, gp.GeoDataFrame)
    if arrow:
        from ._arrow import as_table, column, storage

        try:
            # The inherited pandas stream cannot export geometry.
            if geoframe:
                data = data.to_arrow()
            data = as_table(data, name, table.geometry)
        except (TypeError, ValueError) as e:
            raise SchemaError(f"{name}: cannot read an Arrow table: {e}") from None
        names = data.column_names
    else:
        data = unique_names(data, SchemaError)
        names = list(data)
        for key, values in data.items():
            if (
                not isinstance(key, str)
                or isinstance(values, (str, bytes, Mapping, Set))
                or not hasattr(values, "__len__")
                or not hasattr(values, "__iter__")
            ):
                raise SchemaError(f"{name}.{key}: expected a named column of values")
    if drawing is not None and table.id == table.geometry:
        raise SchemaError(f"{name}.{table.id}: id and geometry need different columns")
    if len(set(names)) != len(names):
        duplicate = next(k for k in names if names.count(k) > 1)
        raise SchemaError(f"{name}.{duplicate}: duplicate column")
    if table.id not in names:
        raise SchemaError(f"{name}.{table.id}: missing column")
    for key in set(table.nulls) | set(table.units):
        if key not in names or key == table.id:
            raise SchemaError(f"{name}.{key}: give units and nulls only for property columns that are present")
    reserved = {table.id}
    if drawing is None:
        if table.z is not None or table.crs is not None:
            raise SchemaError(f"{name}: this kind has no geometry")
    else:
        key = table.geometry
        reserved.add(key)
        if key in table.units or table.z not in (None, "m", "mm"):
            raise SchemaError(f"{name}.{key}: omit units for geometry and set z='m' or 'mm' for XYZ")
        if key in table.nulls and table.nulls[key] != "unknown":
            raise SchemaError(f'{name}.{key}: omit the geometry null policy or use "unknown"')
        if key not in names:
            drawing = None
            if table.crs not in (None, "OGC:CRS84"):
                raise SchemaError(f"{name}.{key}: expected crs='OGC:CRS84', got {table.crs!r}")
        elif not arrow and table.crs != "OGC:CRS84":
            raise SchemaError(f"{name}.{key}: declare crs='OGC:CRS84', got {table.crs!r}")
    raw = column(data, name, table.id, None)[0] if arrow else data[table.id]  # pyrefly: ignore[unbound-name]
    fields = _fields(schema, kind, table, data, [key for key in names if key not in reserved])
    # GeoPandas exports WKB. Older GEOS can lose later heights in that copy.
    # Check the Arrow metadata, then read the original geometry column.
    if drawing is not None and geoframe and gp is not None and isinstance(table.data[table.geometry], gp.GeoSeries):
        storage(data, kind, table)  # pyrefly: ignore[unbound-name]
        data = {table.geometry: table.data[table.geometry]}
    if rows is not None:
        return _recover(schema, kind, table, data, raw, fields, rows, seen, drawing)

    expected_ids = len(raw)
    ids = []
    integer_ids = []
    for i, value in enumerate(raw):
        key = table.prefix + _id(value, f"{name}.{table.id} row {i}")
        if len(key) > 64:
            raise SchemaError(f"{name}.{table.id} row {i}: id with prefix exceeds 64 characters")
        integer_ids.append(not isinstance(value, str))
        if key in seen:
            raise SchemaError(f"{name}.{table.id} row {i}: {key} appears twice")
        seen[key] = kind
        ids.append(key)
    if len(ids) != expected_ids:
        raise SchemaError(f"{name}.{table.id}: column length differs from its values")
    batch = _Batch(table, kind, ids, len(table.prefix), integer_ids, None, schema.kinds.index(kind))
    if drawing is not None:
        batch.names[drawing.name] = table.geometry
    for key, prop, values, units, policy in fields:
        where = f"{name}.{key}"
        batch.names[prop.name] = key
        factor = 1.0
        if issubclass(prop.type, Quantity):
            if len(units) != 1 or not units.issubset(prop.type.units):
                raise SchemaError(
                    f"{where}: expected one consistent unit from {list(prop.type.units)}, got {sorted(units)}"
                )
            unit = units.pop()
            batch.units[key] = unit
            factor = prop.type.factor(unit)
        elif units:
            raise SchemaError(f"{where}: this property has no unit")
        cells = _cells(values, where, prop, policy, factor)
        if len(cells) != len(ids):
            raise SchemaError(f"{where}: length differs from {table.id}")
        if prop.links:
            batch.links.append((prop.number, cells))
        elif prop.type is str:
            empty = {i for i, v in enumerate(cells) if v is None} if policy == "none" else set()
            batch.texts.append((prop.number, cells, empty))
        else:
            batch.numbers.append((prop.number, cells))
    # The row reader supplies an unknown cell for every omitted property.
    # This also controls whether the engine knows a kind is present.
    for prop in schema.of(kind):
        if prop.reverse_of or issubclass(prop.type, Geometry) or prop.name in batch.names:
            continue
        if prop.links:
            batch.links.append((prop.number, [None] * len(ids)))
        elif prop.type is str:
            batch.texts.append((prop.number, [None] * len(ids), set()))
        else:
            batch.numbers.append((prop.number, [math.nan] * len(ids)))
    # A standalone batch is ready for the native loader. A whole map
    # defers its drawings until the last header has been checked.
    if drawings is not None:
        drawings.append(data if drawing is not None else None)
        if drawing is not None and not isinstance(data, Mapping):
            batch.chunk_rows = 8192
    elif drawing is not None:
        batch.positions = _positions_of(batch, data)
    return batch


def _positions_of(batch: _Batch, data: Any, start: int = 0, count: int | None = None) -> Positions:
    table = batch.table
    if isinstance(data, Mapping):
        try:
            from ._positions import python_positions

            points = python_positions(data[table.geometry], batch.kind, table)
        except ModuleNotFoundError as e:
            raise ImportError("Install NumPy to read coordinates or loxodrome[shapely] for Shapely objects") from e
    else:
        from ._arrow import geometry

        points = geometry(data, batch.kind, table, start)
    if len(points.starts) != (len(batch.ids) if count is None else count) + 1:
        raise SchemaError(f"{batch.kind.table}.{table.geometry}: length differs from {table.id}")
    return points


_Field = tuple[str, Property, Any, set[str], str | None]


def _fields(schema: Schema, kind: type[Thing], table: Table, data: Any, names: list[str]) -> Iterable[_Field]:
    name = kind.table
    seen = {p.name: table.geometry for p in schema.of(kind) if issubclass(p.type, Geometry)}
    arrow = not isinstance(data, Mapping)
    if arrow:
        from ._arrow import column

    for key in names:
        where = f"{name}.{key}"
        prop, suffix = _property(schema, kind, key)
        if prop.name in seen:
            raise SchemaError(f"{where}: already supplied as {seen[prop.name]}")
        seen[prop.name] = key
        if arrow:
            values, meta = column(data, name, key, prop)  # pyrefly: ignore[unbound-name]
        else:
            # Unbox a NumPy float column without narrowing, as Arrow does.
            raw = data[key]
            np = sys.modules.get("numpy")
            if prop.type is int and np is not None and type(raw) is np.ndarray and raw.dtype.kind == "f":
                raw = raw.tolist()
            values, meta = raw, None
        units = {u for u in (table.units.get(key), suffix, meta) if u is not None}
        policy = table.nulls.get(key)
        if policy not in (None, "none", "unknown") or (policy == "none" and not (prop.optional or prop.several)):
            raise SchemaError(f"{where}: invalid null policy {policy!r} for this property")
        yield key, prop, values, units, policy


def _recover(
    schema: Schema,
    kind: type[Thing],
    table: Table,
    data: Any,
    raw: Any,
    fields: Iterable[_Field],
    rows: dict[str, Any],
    seen: dict[str, type[Thing]],
    drawing: Property | None,
) -> _Batch:
    # Send every occurrence through the same edit. Dropping rows or opening
    # them separately loses duplicates, blocked links and search evidence.
    name = kind.table
    batch = _Batch(table, kind, [], len(table.prefix), [], None, schema.kinds.index(kind))
    output = []
    for value in raw:
        key = _row_id(value)
        if isinstance(key, str) and key:
            key = table.prefix + key
            seen[key] = kind
        # Keep these aligned with the original rows, even for an unreadable id.
        batch.ids.append(key if isinstance(key, str) else "")
        batch.integer_ids.append(isinstance(value, Integral) and not isinstance(value, bool))
        output.append({"id": key})
    rows[name] = output
    rows["units"][name] = {}
    if len(output) != len(raw):
        raise SchemaError(f"{name}.{table.id}: column length differs from its values")
    if drawing is not None:
        from ._positions import geometry_rows

        batch.names[drawing.name] = table.geometry
        shapes = list(geometry_rows(data, kind, table, drawing))
        if len(shapes) != len(output):
            raise SchemaError(f"{name}.{table.geometry}: length differs from {table.id}")
        for row, shape in zip(output, shapes):
            # A table null denotes an unknown survey, just as it does
            # in the packed reader. Preserve malformed shapes for diagnosis.
            if shape is not None:
                row[drawing.name] = shape
    for key, prop, values, units, policy in fields:
        where = f"{name}.{key}"
        batch.names[prop.name] = key
        if len(units) > 1:
            raise SchemaError(f"{where}: conflicting units {sorted(units)}")
        if units:
            rows["units"][name][prop.name] = units.pop()
        if len(values) != len(output):
            raise SchemaError(f"{where}: length differs from {table.id}")
        for i, (row, value) in enumerate(zip(output, values, strict=True)):
            if value is None:
                if policy is None:
                    raise SchemaError(f"{where} row {i}: state what null means in nulls")
                if policy == "unknown":
                    continue
            elif prop.links:
                # JSON accepts a scalar as a singleton list. Letting it through
                # here would skip source-id resolution in _connect.
                if prop.several and not isinstance(value, (list, tuple)):
                    raise SchemaError(f"{where} row {i}: expected a list of ids")
                if not prop.several and isinstance(value, (list, tuple)):
                    raise SchemaError(f"{where} row {i}: expected one id")
                value = [_row_id(v) for v in value] if prop.several else _row_id(value)
            row[prop.name] = _json_cell(value)
        if prop.links:
            links: list[list[str] | None] = []
            for row in output:
                cell = row.get(prop.name)
                ids: Any = cell if prop.several else [cell]
                # Malformed links must reach the row reader unchanged.
                links.append(ids if isinstance(ids, list) and all(isinstance(v, str) and v for v in ids) else None)
            batch.links.append((prop.number, links))
    return batch


def _property(schema: Schema, kind: type[Thing], key: str) -> tuple[Property, str | None]:
    matches: list[tuple[Property, str | None]] = []
    for prop in schema.of(kind):
        if key == prop.name:
            if prop.reverse_of:
                raise SchemaError(f"{kind.table}.{key}: reverse links follow from {prop.reverse_of}")
            matches.append((prop, None))
        elif issubclass(prop.type, Quantity) and key.startswith(prop.name + "_"):
            unit = key[len(prop.name) + 1 :]
            if unit in prop.type.units:
                matches.append((prop, unit))
    if len(matches) != 1:
        raise SchemaError(f"{kind.table}.{key}: unknown or ambiguous property or unit")
    return matches[0]


def _row_id(value: Any) -> Any:
    # Whole ids in tables are text in JSON. Leave bad ids for the shared reader.
    if isinstance(value, Integral) and not isinstance(value, bool):
        return str(int(value))
    return _json_cell(value)


def _json_cell(value: Any) -> Any:
    # JSON has no nonfinite numbers. An object is invalid for every scalar
    # and link, whereas text or a null could turn the bad cell into a pass.
    if isinstance(value, float) and not math.isfinite(value):
        return {"nonfinite": str(value)}
    return value


def _id(value: Any, where: str) -> str:
    if type(value) is int or (isinstance(value, Integral) and not isinstance(value, bool)):
        if -(10**63) < int(value) < 10**64:
            return str(int(value))
    if not isinstance(value, str) or not re.fullmatch("[!-~]{1,64}", value):
        raise SchemaError(
            f"{where}: expected a whole number or an id of 1 to 64 printable ASCII characters without spaces"
        )
    return value


def _cells(values: Iterable[Any], where: str, prop: Property, policy: str | None, factor: float) -> list[Any]:
    result: list[Any] = []
    for i, value in enumerate(values):
        if value is None:
            if policy is None:
                raise SchemaError(f"{where} row {i}: state what null means in nulls")
            if prop.links:
                value = None if policy == "unknown" else []
            elif prop.type is not str:
                value = math.nan if policy == "unknown" else math.inf
        elif prop.links:
            if prop.several:
                if not isinstance(value, (list, tuple)):
                    raise SchemaError(f"{where} row {i}: expected a list of ids")
                value = [_id(v, f"{where} row {i} link {k}") for k, v in enumerate(value)]
            else:
                value = [_id(value, f"{where} row {i}")]
        elif prop.type is str:
            if not isinstance(value, str) or (prop.choices and value not in prop.choices):
                raise SchemaError(f"{where} row {i}: expected {prop.choices or 'text'}, got {value!r}")
        elif prop.type is bool:
            if not isinstance(value, bool):
                raise SchemaError(f"{where} row {i}: expected true or false")
        elif (
            type(value) not in (int, float)
            or (prop.type is int and type(value) is float and not value.is_integer())
            or abs(value) >= 2**53
            or not math.isfinite(value)
            or abs(value * factor) >= 2**53
        ):
            raise SchemaError(f"{where} row {i}: expected a finite {prop.type.__name__} within the exact numeric range")
        elif prop.unit:
            value = whole(value * factor)
        result.append(value)
    return result
