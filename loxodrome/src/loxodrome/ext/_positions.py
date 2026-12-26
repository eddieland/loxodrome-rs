"""The rules engine keeps ordered vertices, one ring per area and whole micrometers."""

from __future__ import annotations

import struct
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import import_module
from typing import Any

import numpy as np

from loxodrome.rules import SchemaError, Thing

from .tables import Table

_UM = {"m": 1_000_000, "mm": 1000, "um": 1}
_MIN_HEIGHT_UM = -(2**31) * 1000
_MAX_HEIGHT_UM = (2**31 - 1) * 1000

SHAPES = {"point": "Point", "line": "LineString", "area": "Polygon"}


@dataclass
class Positions:
    """Half-open ranges into parallel arrays of coordinates."""

    starts: Any
    lat: Any
    lon: Any
    heights: Any


def shapely_positions(values: Sequence[Any], kind: type[Thing], table: Table) -> Positions:
    """Read the coordinate sequences, avoiding operations that flatten a shape."""
    shapely = import_module("shapely")
    where = f"{kind.table}.{table.geometry}"
    if table.crs not in ("OGC:CRS84", "EPSG:4326", 4326):
        raise SchemaError(f"{where}: declare crs='OGC:CRS84' or 'EPSG:4326', got {table.crs!r}")

    def shapes() -> Iterable[Any]:
        for i, g in enumerate(values):
            at = f"{where} row {i}"
            if not isinstance(g, shapely.Geometry) or g.is_empty:
                raise SchemaError(f"{at}: missing or empty geometry")
            if g.geom_type != SHAPES[kind.shape]:
                raise SchemaError(f"{at}: expected {SHAPES[kind.shape]}, got {g.geom_type}")
            if getattr(g, "has_m", False):
                raise SchemaError(f"{at}: M is not a height")
            if (srid := shapely.get_srid(g)) not in (0, 4326):
                raise SchemaError(f"{at}: unexpected SRID {srid}")
            if kind.shape == "area":
                if g.interiors:
                    raise SchemaError(f"{at}: a ring with a hole needs another representation")
                g = g.exterior
            yield np.asarray(g.coords)

    return sequences(shapes(), kind, table)


def wkb_positions(values: Iterable[bytes], kind: type[Thing], table: Table) -> Positions:
    """Read OGC/ISO XY or XYZ, including the common EWKB Z flag."""

    def shapes() -> Iterable[Any]:
        for i, raw in enumerate(values):
            try:
                yield _wkb(raw, kind.shape)
            except (ValueError, TypeError, IndexError, struct.error) as e:
                raise SchemaError(f"{kind.table}.{table.geometry} row {i}: invalid WKB: {e}") from None

    return sequences(shapes(), kind, table)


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


def sequences(shapes: Iterable[Any], kind: type[Thing], table: Table) -> Positions:
    """Join coordinate sequences before scaling, retaining each row boundary."""
    dim = 3 if table.z is not None else 2
    parts = []
    starts = [0]
    for i, part in enumerate(shapes):
        if part.shape[1] != dim:
            raise SchemaError(
                f"{kind.table}.{table.geometry} row {i}: Z differs from declaration, set z='m', 'mm' or 'um' for XYZ"
            )
        parts.append(part)
        starts.append(starts[-1] + len(part))
    coords = np.concatenate(parts) if parts else np.empty((0, dim))
    return positions(np.asarray(starts), list(coords.T), kind, table)


def positions(starts: Any, axes: Sequence[Any], kind: type[Thing], table: Table) -> Positions:
    """Quantize after checking finite coordinates and dimensions, including the closing vertex."""
    where = f"{kind.table}.{table.geometry}"
    if (table.z is not None and table.z not in _UM) or len(axes) != (2 if table.z is None else 3):
        raise SchemaError(f"{where}: Z differs from declaration, set z='m', 'mm' or 'um' for XYZ")
    lengths = np.diff(starts)
    minimum = {"point": 1, "line": 2, "area": 4}[kind.shape]
    if np.any(lengths < minimum):
        raise SchemaError(f"{where} row {np.argmin(lengths >= minimum)}: empty or fewer than {minimum} positions")

    def check(bad: Any, message: str) -> None:
        if np.any(bad):
            index = np.argmax(bad)
            row = np.searchsorted(starts, index, side="right") - 1
            raise SchemaError(f"{where} row {row} vertex {index - starts[row]}: {message}")

    x, y = axes[:2]
    check(~np.isfinite(x) | (np.abs(x) > 180), "longitude outside [-180, 180] or missing")
    check(~np.isfinite(y) | (np.abs(y) > 90), "latitude outside [-90, 90] or missing")
    heights = None
    if table.z is not None:
        scale = _UM[table.z]
        z = axes[2]
        check(
            ~np.isfinite(z) | (z < _MIN_HEIGHT_UM / scale) | (z > _MAX_HEIGHT_UM / scale),
            f"missing or invalid height, expected {_MIN_HEIGHT_UM / scale} to {_MAX_HEIGHT_UM / scale} {table.z}",
        )
        # Multiplication alone can put an exact input like 1.000001 m just off
        # the grid. Accept only a candidate that reconstructs the source double.
        heights = np.rint(z * scale).astype(np.int64)
        check(heights / scale != z, "height must be a whole number of micrometers")
    lat = _whole(y * 1e9, np.int64)
    lon = _whole(x * 1e9, np.int64)
    lon[lon == 180_000_000_000] = -180_000_000_000
    lon[np.abs(lat) == 90_000_000_000] = 0
    if kind.shape == "area":
        first, last = starts[:-1], starts[1:] - 1
        for values in axes:
            differs = values[first] != values[last]
            if np.any(differs):
                raise SchemaError(f"{where} row {np.argmax(differs)}: ring must close, including its height")
        lat, lon = np.delete(lat, last), np.delete(lon, last)
        if heights is not None:
            heights = np.delete(heights, last)
        starts = starts - np.arange(len(starts))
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
