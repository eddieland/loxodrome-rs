"""Keep ordered vertices, one ring per area and whole heights in the survey unit."""

from __future__ import annotations

import math
import struct
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from typing import Any, cast

import numpy as np

from loxodrome.rules import SchemaError, Thing
from loxodrome.rules.drawing import GeoLineMaybeZ
from loxodrome.rules.quantities import whole
from loxodrome.rules.schema import Property

from .tables import Table

SHAPES = {"point": "Point", "line": "LineString", "area": "Polygon"}


@dataclass
class Positions:
    """Half-open ranges into parallel arrays of coordinates."""

    starts: Any
    lat: Any
    lon: Any
    heights: Any


def python_positions(values: Sequence[Any], kind: type[Thing], table: Table) -> Positions:
    """Read the coordinate sequences, avoiding operations that flatten a shape."""
    where = f"{kind.table}.{table.geometry}"
    shapes = (_shape(g, kind, f"{where} row {i}") for i, g in enumerate(values))
    return sequences(shapes, kind, table)


def _shape(g: Any, kind: type[Thing], at: str) -> Any:
    """Read one geometry without dropping extra parts or measures."""
    # GeoSeries also normalizes a scalar NaN to a missing shape. A NaN
    # inside a coordinate belongs to the drawing and must be checked.
    if g is None or (isinstance(g, (float, np.floating)) and np.isnan(g)):
        return None
    if cast(Any, np.ma).is_masked(g):
        raise SchemaError(f"{at}: missing geometry or coordinate")
    if isinstance(g, (list, tuple, np.ndarray)):
        try:
            coords = np.asarray(g)
        except (ValueError, TypeError, OverflowError):
            raise SchemaError(f"{at}: expected a sequence of XY or XYZ positions") from None
        if kind.shape == "point" and coords.ndim == 1:
            coords = coords[None, :]
        elif kind.shape == "point":
            raise SchemaError(f"{at}: expected one point")
        if coords.ndim != 2 or coords.shape[1] not in (2, 3) or coords.dtype.kind not in "iuf":
            raise SchemaError(f"{at}: expected numeric XY or XYZ positions")
        coords = coords.astype(np.float64, copy=False)
        if kind.shape == "line" and coords.shape[1] == 3 and isinstance(g, (list, tuple)):
            # NumPy promotes a mixed row's True to 1. Keep a bad sample
            # distinct from NaN, which means an unmeasured vertex.
            for i, vertex in enumerate(g):
                if isinstance(vertex[2], (bool, np.bool_)):
                    coords[i, 2] = np.inf
        return coords

    from .shapely import _coordinates

    shapely = import_module("shapely")
    if not isinstance(g, shapely.Geometry) or g.is_empty:
        raise SchemaError(f"{at}: missing or empty geometry")
    if g.geom_type != SHAPES[kind.shape]:
        raise SchemaError(f"{at}: expected {SHAPES[kind.shape]}, got {g.geom_type}")
    if getattr(g, "has_m", False):
        raise SchemaError(f"{at}: M is not a height")
    if (srid := shapely.get_srid(g)) != 0:
        raise SchemaError(f"{at}: unexpected SRID {srid}")
    if kind.shape == "area" and g.interiors:
        raise SchemaError(f"{at}: a ring with a hole needs another representation")
    return _coordinates(g)


def wkb_positions(values: Iterable[bytes | None], kind: type[Thing], table: Table, offset: int = 0) -> Positions:
    """Read OGC/ISO XY or XYZ, including the common EWKB Z flag."""

    def shapes() -> Iterable[Any]:
        for i, raw in enumerate(values, offset):
            try:
                yield None if raw is None else _wkb(raw, kind.shape)
            except (ValueError, TypeError, IndexError, struct.error) as e:
                raise SchemaError(f"{kind.table}.{table.geometry} row {i}: invalid WKB: {e}") from None

    return sequences(shapes(), kind, table, offset)


def _wkb(raw: bytes, shape: str) -> Any:
    if raw[0] not in (0, 1):
        raise ValueError("bad byte order")
    order = "<" if raw[0] else ">"
    code = struct.unpack_from(order + "I", raw, 1)[0]
    expected = {"point": 1, "line": 2, "area": 3}[shape]
    if code not in (expected, 1000 + expected, 0x80000000 + expected):
        raise ValueError(f"expected one XY or XYZ {SHAPES[shape]} without M or SRID")
    dim = 2 if code == expected else 3
    offset = 5
    if shape == "area":
        if struct.unpack_from(order + "I", raw, offset)[0] != 1:
            raise ValueError("polygon is empty or has a hole")
        offset += 4
    count = 1
    if shape != "point":
        count = struct.unpack_from(order + "I", raw, offset)[0]
        offset += 4
    if len(raw) != offset + 8 * dim * count:
        raise ValueError("wrong length")
    return np.frombuffer(raw, dtype=order + "f8", offset=offset).reshape(count, dim)


def sequences(shapes: Iterable[Any], kind: type[Thing], table: Table, offset: int = 0) -> Positions:
    """Join coordinate sequences before scaling, retaining each row boundary."""
    dim = 3 if table.z is not None else 2
    parts = []
    starts = [0]
    missing = []
    for i, part in enumerate(shapes):
        if part is None:
            missing.append(i)
            starts.append(starts[-1])
            continue
        if dim == 3 and part.shape[1] == 2 and kind.shape == "line":
            raise SchemaError(
                f"{kind.table}.{table.geometry} row {offset + i}: expected XYZ, got XY. "
                "Older Shapely cannot tell an XY line from one with all heights unknown. "
                "Use rows with null heights or the original XYZ coordinates with NaN."
            )
        if part.shape[1] != dim:
            raise SchemaError(
                f"{kind.table}.{table.geometry} row {offset + i}: Z differs from declaration, set z='m' or 'mm' for XYZ"
            )
        parts.append(part)
        starts.append(starts[-1] + len(part))
    coords = np.concatenate(parts) if parts else np.empty((0, dim))
    return positions(np.asarray(starts), list(coords.T), kind, table, missing, offset)


_UM = {"m": 1_000_000, "mm": 1000, "um": 1}


def _survey(z: Any, source: str, unit: str) -> Any:
    # Only accept a grid point if it reproduces the source exactly.
    # For instance 1.001 m is 1001 mm even when the product falls just short.
    scale = _UM[source] / _UM[unit]
    with np.errstate(over="ignore"):
        candidate = np.rint(z * scale)
        return np.where(np.isnan(z) | (candidate / scale == z), candidate, np.inf)


def positions(
    starts: Any, axes: Sequence[Any], kind: type[Thing], table: Table, missing: Any, offset: int = 0
) -> Positions:
    """Check every vertex, including the closing one. Keep missing Z until the native conversion."""
    where = f"{kind.table}.{table.geometry}"
    if table.z not in (None, "m", "mm") or len(axes) != (2 if table.z is None else 3):
        raise SchemaError(f"{where}: Z differs from declaration, set z='m' or 'mm' for XYZ")
    lengths = np.diff(starts)
    minimum = {"point": 1, "line": 2, "area": 4}[kind.shape]
    # Only an absent cell can give a zero-width range. The engine checks
    # whether the schema permits that absence for this kind.
    short = lengths < minimum
    short[missing] = False
    if np.any(short):
        raise SchemaError(f"{where} row {offset + np.argmax(short)}: empty or fewer than {minimum} positions")

    def check(bad: Any, message: str) -> None:
        if np.any(bad):
            row = np.searchsorted(starts, np.argmax(bad), side="right") - 1
            raise SchemaError(f"{where} row {offset + row}: {message}")

    x, y = axes[:2]
    check(~np.isfinite(x) | (np.abs(x) > 180), "longitude outside [-180, 180] or missing")
    check(~np.isfinite(y) | (np.abs(y) > 90), "latitude outside [-90, 90] or missing")
    heights = None
    if len(axes) == 3:
        prop = next((p for p in kind.schema.of(kind) if p.height_unit), None)
        if prop is None or not prop.height_unit or not table.z:
            raise SchemaError(f"{where}: unexpected height")
        unit = prop.height_unit
        z = _survey(axes[2], table.z, unit)
        if prop.type is not GeoLineMaybeZ:
            check(np.isnan(z), "missing height")
        name = {"m": "metres", "mm": "millimetres", "um": "micrometres"}[unit]
        repair = "Round before importing." if unit == "um" else "Choose a finer unit or round before importing."
        check(np.isinf(z), f"invalid height. Heights here must be whole {name} ({unit}). {repair}")
        heights = z * _UM[unit] / 1000
        check((heights < -2147483648) | (heights > 2147483647), "height outside the survey range")
    lat = _whole(y * 1e9, np.int64)
    lon = _whole(x * 1e9, np.int64)
    lon[lon == 180_000_000_000] = -180_000_000_000
    lon[np.abs(lat) == 90_000_000_000] = 0
    if kind.shape == "area":
        rings = np.flatnonzero(lengths)
        first, last = starts[rings], starts[rings + 1] - 1
        for values in axes:
            differs = values[first] != values[last]
            if np.any(differs):
                raise SchemaError(
                    f"{where} row {offset + rings[np.argmax(differs)]}: ring must close, including its height"
                )
        lat, lon = np.delete(lat, last), np.delete(lon, last)
        if heights is not None:
            heights = np.delete(heights, last)
        starts[1:] -= np.cumsum(lengths != 0, dtype=starts.dtype)
    if starts[-1] > 2**32 - 1:
        raise SchemaError(f"{where}: too many vertices")
    return Positions(starts.astype(np.uint32), lat, lon, heights)


def _whole(values: Any, dtype: Any) -> Any:
    # As in rules.quantities.whole. Adding 0.5 first can round a near tie twice.
    whole = values.astype(dtype)
    fraction = values - whole
    whole += fraction >= 0.5
    whole -= fraction <= -0.5
    return whole


def geometry_rows(data: Any, kind: type[Thing], table: Table, prop: Property) -> Iterable[Any]:
    """Keep each source ordinal, including unreadable outlines and partial heights."""
    where = f"{kind.table}.{table.geometry}"
    if table.z not in (None, "m", "mm"):
        raise SchemaError(f"{where}: set z='m' or 'mm' for XYZ")
    if isinstance(data, Mapping):
        for g in data[table.geometry]:
            try:
                yield _drawing(_shape(g, kind, where), kind.shape, table, prop)
            except SchemaError:
                yield []
        return

    from ._arrow import native_axes, storage

    array, wkb = storage(data, kind, table)
    if not wkb:
        array = array.combine_chunks()
        _, axes = native_axes(array.slice(0, 0), kind, table)
        if len(axes) != (3 if table.z else 2):
            raise SchemaError(f"{where}: Z differs from declaration")
    for i in range(len(array)):
        if not array[i].is_valid:
            yield None
            continue
        try:
            if wkb:
                coords = _wkb(array[i].as_py(), kind.shape)
            else:
                _, axes = native_axes(array.slice(i, 1), kind, table)
                coords = np.column_stack(axes)
            yield _drawing(coords, kind.shape, table, prop)
        except (SchemaError, ValueError, TypeError, IndexError, struct.error):
            yield []


def _drawing(coords: Any, shape: str, table: Table, prop: Property) -> Any:
    # [] is an invalid plan even for an optional geometry. Never drop a row
    # or guess a position when its encoding cannot represent a JSON drawing.
    if coords is None:
        return None
    if coords.shape[1] == 3 and not table.z:
        return []
    if table.z and not prop.height_unit:
        return []
    if shape == "area":
        if len(coords) < 4 or not np.array_equal(coords[0], coords[-1]):
            return []
        coords = coords[:-1]
    if coords.shape[1] == 3 and table.z and prop.height_unit:
        coords = coords.copy()
        coords[:, 2] = _survey(coords[:, 2], table.z, prop.height_unit)
    vertices = []
    for x, y, *z in coords.tolist():
        if not math.isfinite(x * 1e9) or not math.isfinite(y * 1e9):
            return []
        lon, lat = whole(x * 1e9), whole(y * 1e9)
        if abs(lon) <= 180_000_000_000 and abs(lat) <= 90_000_000_000:
            if abs(x) > 180 or abs(y) > 90:
                return []
            if abs(lat) == 90_000_000_000:
                lon = 0
            elif lon == 180_000_000_000:
                lon = -180_000_000_000
        vertex: list[Any] = [lon, lat]
        if prop.type is GeoLineMaybeZ and (not table.z or (z and math.isnan(z[0]))):
            vertex.append(None)
        elif z:
            vertex.append(int(z[0]) if math.isfinite(z[0]) else "invalid")
        vertices.append(vertex)
    if shape == "point":
        return vertices[0]
    return {"shell": vertices} if shape == "area" else vertices
