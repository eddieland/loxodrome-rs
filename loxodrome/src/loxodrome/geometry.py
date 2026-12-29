"""Rust-backed geometry wrappers exposed to Python callers."""

from __future__ import annotations

from collections.abc import Iterator
from math import isfinite
from typing import Sequence

from . import _loxodrome_rs
from .errors import InvalidGeometryError
from .types import AltitudeM, Latitude, Longitude
from .types import BoundingBox as BoundingBoxTuple
from .types import Point as PointTuple
from .types import Point3D as Point3DTuple

__all__ = (
    "Ellipsoid",
    "Point",
    "Point3D",
    "BoundingBox",
    "Polygon",
    "LineString",
)


class Ellipsoid:
    """Define the equatorial and polar radii in metres, in that order.

    Both axes must be finite and positive. The major axis must be at least
    as long as the minor axis. Bad dimensions raise InvalidGeometryError.
    If twice the major axis plus the minor axis overflows, the mean
    radius is invalid and raises InvalidEllipsoidError. Use smaller
    axes in metres, or `Ellipsoid.wgs84()` for Earth.
    """

    __slots__ = ("_handle",)

    def __init__(self, semi_major_axis_m: float, semi_minor_axis_m: float) -> None:
        """Initialize an ellipsoid from semi-major/minor axes in meters."""
        _validate_axis(semi_minor_axis_m, name="semi_minor_axis_m")
        _validate_axis(semi_major_axis_m, name="semi_major_axis_m")

        if semi_major_axis_m < semi_minor_axis_m:
            raise InvalidGeometryError(
                f"semi_major_axis_m must be >= semi_minor_axis_m: {semi_major_axis_m!r} < {semi_minor_axis_m!r}"
            )

        self._handle = _loxodrome_rs.Ellipsoid(semi_major_axis_m, semi_minor_axis_m)

    @classmethod
    def _from_handle(cls, handle: _loxodrome_rs.Ellipsoid) -> "Ellipsoid":
        instance = cls.__new__(cls)
        instance._handle = handle
        return instance

    @classmethod
    def wgs84(cls) -> "Ellipsoid":
        """Return the WGS84 reference ellipsoid."""
        return cls._from_handle(_loxodrome_rs.Ellipsoid.wgs84())

    @property
    def semi_major_axis_m(self) -> float:
        """Semi-major axis in meters."""
        return float(self._handle.semi_major_axis_m)

    @property
    def semi_minor_axis_m(self) -> float:
        """Semi-minor axis in meters."""
        return float(self._handle.semi_minor_axis_m)

    def to_tuple(self) -> tuple[float, float]:
        """Return a tuple representation `(semi_major_axis_m, semi_minor_axis_m)`."""
        return self._handle.to_tuple()

    def __iter__(self) -> Iterator[float]:
        """Iterate over the semi-major and semi-minor axes."""
        yield from self.to_tuple()

    def __repr__(self) -> str:
        """Return a string representation of the ellipsoid."""
        return f"Ellipsoid(semi_major_axis_m={self.semi_major_axis_m}, semi_minor_axis_m={self.semi_minor_axis_m})"

    def __eq__(self, other: object) -> bool:
        """Check equality with another Ellipsoid."""
        if not isinstance(other, Ellipsoid):
            return NotImplemented
        return self.to_tuple() == other.to_tuple()


class Point:
    """A position in degrees, latitude first.

    Give `lat` from −90 to 90 and `lon` from −180 to 180, inclusive.
    InvalidGeometryError covers out-of-range values, infinities, NaN and
    booleans. A swapped pair can still fall in range. Use named arguments
    when reading a table.

    >>> from loxodrome import Point
    >>> Point(lat=4, lon=120).to_tuple()
    (4.0, 120.0)
    """

    __slots__ = ("_handle",)

    def __init__(self, lat: Latitude, lon: Longitude) -> None:
        """Initialize a Point from latitude and longitude in degrees."""
        latitude = _coerce_latitude(lat)
        longitude = _coerce_longitude(lon)
        self._handle = _loxodrome_rs.Point(latitude, longitude)

    @property
    def lat(self) -> Latitude:
        """Return the latitude in degrees."""
        return float(self._handle.lat)

    @property
    def lon(self) -> Longitude:
        """Return the longitude in degrees."""
        return float(self._handle.lon)

    def to_tuple(self) -> PointTuple:
        """Return (latitude, longitude) in degrees."""
        return self._handle.to_tuple()

    def __iter__(self) -> Iterator[float]:
        """Iterate over the latitude and longitude in degrees."""
        yield from self.to_tuple()

    def __repr__(self) -> str:
        """Return a string representation of the Point."""
        return f"Point(lat={self.lat}, lon={self.lon})"

    def __eq__(self, other: object) -> bool:
        """Check equality with another Point."""
        if not isinstance(other, Point):
            return NotImplemented
        return self.to_tuple() == other.to_tuple()

    @classmethod
    def _from_handle(cls, handle: _loxodrome_rs.Point) -> "Point":
        instance = cls.__new__(cls)
        instance._handle = handle
        return instance


class Point3D:
    """A position in degrees and a height in metres above the ellipsoid.

    Use the latitude and longitude ranges of Point. Negative heights are
    allowed. InvalidGeometryError covers invalid angles and non-finite
    heights. Convert heights to a common datum before comparing them.
    """

    __slots__ = ("_handle",)

    def __init__(
        self,
        lat: Latitude,
        lon: Longitude,
        altitude_m: AltitudeM,
    ) -> None:
        """Initialize a 3D point from latitude/longitude in degrees and altitude in meters."""
        latitude = _coerce_latitude(lat)
        longitude = _coerce_longitude(lon)
        altitude = _coerce_altitude(altitude_m)
        self._handle = _loxodrome_rs.Point3D(latitude, longitude, altitude)

    @property
    def lat(self) -> Latitude:
        """Return the latitude in degrees."""
        return float(self._handle.lat)

    @property
    def lon(self) -> Longitude:
        """Return the longitude in degrees."""
        return float(self._handle.lon)

    @property
    def altitude_m(self) -> AltitudeM:
        """Return the altitude in meters."""
        return float(self._handle.altitude_m)

    def to_tuple(self) -> Point3DTuple:
        """Return latitude, longitude and altitude in constructor order."""
        return self._handle.to_tuple()

    def __iter__(self) -> Iterator[float]:
        """Iterate over the latitude, longitude, and altitude."""
        yield from self.to_tuple()

    def __repr__(self) -> str:
        """Return a string representation of the 3D point."""
        return f"Point3D(lat={self.lat}, lon={self.lon}, altitude_m={self.altitude_m})"

    def __eq__(self, other: object) -> bool:
        """Check equality with another Point3D."""
        if not isinstance(other, Point3D):
            return NotImplemented
        return self.to_tuple() == other.to_tuple()


_LATITUDE_MIN_DEGREES = -90.0
_LATITUDE_MAX_DEGREES = 90.0
_LONGITUDE_MIN_DEGREES = -180.0
_LONGITUDE_MAX_DEGREES = 180.0


def _validate_axis(value: float, *, name: str) -> None:
    """Convert an axis length into a finite positive float."""
    if not isfinite(value):
        raise InvalidGeometryError(f"{name} must be finite: {value!r}")

    if value <= 0.0:
        raise InvalidGeometryError(f"{name} must be greater than 0 meters: {value!r}")


def _coerce_coordinate(
    value: float,
    *,
    min_value: float,
    max_value: float,
    name: str,
) -> float:
    """Convert an input into a finite float within the allowed bounds."""
    if isinstance(value, bool):
        raise InvalidGeometryError(f"{name} must be a float, not bool: {value!r}")

    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as exc:
        raise InvalidGeometryError(f"{name} must be convertible to float: {value!r}") from exc

    if not isfinite(numeric_value):
        raise InvalidGeometryError(f"{name} must be finite: {numeric_value!r}")

    if numeric_value < min_value or numeric_value > max_value:
        raise InvalidGeometryError(f"{name} {numeric_value!r} outside valid range [{min_value}, {max_value}]")

    return numeric_value


def _coerce_latitude(lat: float) -> Latitude:
    return _coerce_coordinate(
        lat,
        min_value=_LATITUDE_MIN_DEGREES,
        max_value=_LATITUDE_MAX_DEGREES,
        name="lat",
    )


def _coerce_longitude(lon: float) -> Longitude:
    return _coerce_coordinate(
        lon,
        min_value=_LONGITUDE_MIN_DEGREES,
        max_value=_LONGITUDE_MAX_DEGREES,
        name="lon",
    )


def _coerce_altitude(altitude_m: float) -> AltitudeM:
    if isinstance(altitude_m, bool):
        raise InvalidGeometryError(f"altitude_m must be a float, not bool: {altitude_m!r}")

    try:
        numeric_value = float(altitude_m)
    except (TypeError, ValueError) as exc:
        raise InvalidGeometryError(f"altitude_m must be convertible to float: {altitude_m!r}") from exc

    if not isfinite(numeric_value):
        raise InvalidGeometryError(f"altitude_m must be finite: {numeric_value!r}")

    return numeric_value


def _coerce_point_like(value: Point | PointTuple) -> PointTuple:
    if isinstance(value, Point):
        return value.to_tuple()
    if isinstance(value, tuple) and len(value) == 2:
        lat, lon = value
        return (_coerce_latitude(lat), _coerce_longitude(lon))
    raise InvalidGeometryError(f"expected Point or (lat, lon) tuple, got {type(value).__name__}")


class BoundingBox:
    """Clip by south, north, west and east limits in degrees, including the edges.

    For a box crossing the date line, put the larger longitude first,
    as in `BoundingBox(-5, 5, 175, -175)`. Invalid angles or a minimum
    latitude above the maximum raise InvalidGeometryError.
    """

    __slots__ = ("_handle",)

    def __init__(
        self,
        min_lat: Latitude,
        max_lat: Latitude,
        min_lon: Longitude,
        max_lon: Longitude,
    ) -> None:
        """Initialize a BoundingBox from min/max latitude and longitude in degrees."""
        min_latitude = _coerce_latitude(min_lat)
        max_latitude = _coerce_latitude(max_lat)
        min_longitude = _coerce_longitude(min_lon)
        max_longitude = _coerce_longitude(max_lon)

        if min_latitude > max_latitude:
            raise InvalidGeometryError(f"min_lat must not exceed max_lat: {min_latitude} > {max_latitude}")

        self._handle = _loxodrome_rs.BoundingBox(
            min_latitude,
            max_latitude,
            min_longitude,
            max_longitude,
        )

    @property
    def min_lat(self) -> Latitude:
        """Return the minimum latitude in degrees."""
        return float(self._handle.min_lat)

    @property
    def max_lat(self) -> Latitude:
        """Return the maximum latitude in degrees."""
        return float(self._handle.max_lat)

    @property
    def min_lon(self) -> Longitude:
        """Return the minimum longitude in degrees."""
        return float(self._handle.min_lon)

    @property
    def max_lon(self) -> Longitude:
        """Return the maximum longitude in degrees."""
        return float(self._handle.max_lon)

    def to_tuple(self) -> BoundingBoxTuple:
        """Return the bounding box as a tuple of degrees."""
        return self._handle.to_tuple()

    def __iter__(self) -> Iterator[float]:
        """Iterate over the bounding box coordinates in degrees."""
        yield from self.to_tuple()

    def __repr__(self) -> str:
        """Return a string representation of the BoundingBox."""
        return (
            "BoundingBox("
            f"min_lat={self.min_lat}, "
            f"max_lat={self.max_lat}, "
            f"min_lon={self.min_lon}, "
            f"max_lon={self.max_lon}"
            ")"
        )

    def __eq__(self, other: object) -> bool:
        """Check equality with another BoundingBox."""
        if not isinstance(other, BoundingBox):
            return NotImplemented
        return self.to_tuple() == other.to_tuple()


class Polygon:
    """A closed exterior ring and optional closed holes in latitude, longitude degrees.

    Repeat the first vertex at the end of each ring. Supply Point objects or
    pairs. Draw the exterior counterclockwise and holes clockwise with east
    to the right. Use simple rings with nonzero area. Keep every hole
    strictly inside the exterior, including its edges. These checks use
    the exact binary coordinates on a flat longitude and latitude
    plot. Invalid rings or contact with the exterior raise
    InvalidGeometryError. Check self-intersections and
    overlap between holes separately.
    """

    __slots__ = ("_handle",)

    def __init__(
        self,
        exterior: Sequence[Point | PointTuple],
        holes: Sequence[Sequence[Point | PointTuple]] | None = None,
    ) -> None:
        """Initialize a polygon boundary with CCW exterior and optional CW holes."""
        exterior_ring = [_coerce_point_like(vertex) for vertex in exterior]
        hole_rings = [[_coerce_point_like(vertex) for vertex in ring] for ring in holes or []]
        self._handle = _loxodrome_rs.Polygon(exterior_ring, hole_rings)

    def __repr__(self) -> str:
        """Return a concise representation for debugging."""
        return f"Polygon(num_holes={len(self.to_tuple()[1])})"

    def to_tuple(self) -> tuple[list[PointTuple], list[list[PointTuple]]]:
        """Return a tuple of exterior and holes for inspection."""
        exterior, holes = self._handle.to_tuple()
        return list(exterior), [list(ring) for ring in holes]


class LineString:
    """Join ordered Points or (latitude, longitude) pairs in degrees.

    Consecutive duplicates collapse. Fewer than two distinct vertices or
    invalid coordinates raise InvalidGeometryError.
    """

    __slots__ = ("_handle",)

    def __init__(self, vertices: Sequence[Point | PointTuple]) -> None:
        """Initialize a LineString from vertices."""
        coords = [_coerce_point_like(vertex) for vertex in vertices]
        self._handle = _loxodrome_rs.LineString(coords)

    def to_tuple(self) -> list[PointTuple]:
        """Return vertices as `(lat, lon)` tuples."""
        return list(self._handle.to_tuple())

    def densify(
        self,
        max_segment_length_m: float | None = 100.0,
        max_segment_angle_deg: float | None = 0.1,
        sample_cap: int = 50_000,
    ) -> list[Point]:
        """Sample each great-circle arc, including the ends, in vertex order.

        Give a positive maximum step in metres, a positive central angle in
        degrees, or both. The tighter bound wins. Use None to disable a
        bound. Each supplied step must be finite and positive. Even a
        path of zero length needs one sample. A cap error counts the whole
        line. Use coarser spacing if the samples cannot fit in memory.
        Invalid or missing steps and counts above the cap or storage
        limit raise InvalidGeometryError.

        >>> from loxodrome import LineString
        >>> line = LineString([(0, 0), (0, 1)])
        >>> len(line.densify(None, 0.6))
        3
        """
        samples = self._handle.densify(max_segment_length_m, max_segment_angle_deg, int(sample_cap))
        return [Point._from_handle(sample) for sample in samples]

    def __iter__(self) -> Iterator[Point]:
        """Iterate over vertices as Point instances."""
        for lat, lon in self.to_tuple():
            yield Point(lat, lon)

    def __len__(self) -> int:
        """Return the number of vertices."""
        return len(self._handle)

    def __repr__(self) -> str:
        """Return a concise representation for debugging."""
        return f"LineString(num_vertices={len(self)})"
