"""Optional Shapely interoperability helpers.

Imports are guarded so Shapely remains an opt-in dependency.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ..errors import InvalidGeometryError
from ..geometry import BoundingBox, LineString, Point, Point3D

try:
    import numpy as np
    import shapely
    from shapely.geometry import LineString as ShapelyLineString
    from shapely.geometry import Point as ShapelyPoint
    from shapely.geometry import Polygon as ShapelyPolygon
    from shapely.geometry import box as shapely_box
except ModuleNotFoundError as exc:
    raise ImportError(
        "Shapely is required for interop helpers; install the optional extra with "
        "`pip install loxodrome[shapely]` or add `shapely` to your environment."
    ) from exc
__all__ = ("from_shapely", "to_shapely")


@runtime_checkable
class _PointLike(Protocol):
    x: float
    y: float
    has_z: bool

    @property
    def z(self) -> float: ...


@runtime_checkable
class _PolygonLike(Protocol):
    bounds: tuple[float, float, float, float]

    def equals(self, other: Any) -> bool: ...


def to_shapely(geometry: Point | Point3D | BoundingBox | LineString) -> Any:
    """Make a Shapely point, line or rectangular polygon.

    Swap latitude and longitude to X longitude and Y latitude in degrees.
    Point3D keeps its height in metres. A box spanning the date line loses
    its wrap in a planar rectangle. Split it before conversion. Unsupported
    types, including a general Polygon, raise TypeError.
    """
    if isinstance(geometry, Point):
        latitude, longitude = geometry.to_tuple()
        return ShapelyPoint(longitude, latitude)
    if isinstance(geometry, Point3D):
        latitude, longitude, altitude_m = geometry.to_tuple()
        return ShapelyPoint(longitude, latitude, altitude_m)
    if isinstance(geometry, BoundingBox):
        min_lat, max_lat, min_lon, max_lon = geometry.to_tuple()
        return shapely_box(min_lon, min_lat, max_lon, max_lat)
    if isinstance(geometry, LineString):
        coords = [(lon, lat) for lat, lon in geometry.to_tuple()]
        return ShapelyLineString(coords)

    raise TypeError(
        "to_shapely expects a loxodrome geometry type (Point, Point3D, LineString, BoundingBox), "
        f"got {type(geometry).__name__}",
    )


def from_shapely(geometry: _PointLike | _PolygonLike) -> Point | Point3D | BoundingBox | LineString:
    """Read a Shapely point, 2D line or axis-aligned rectangle.

    X is longitude and Y is latitude in degrees. A point with Z gives
    Point3D with height in metres. A rectangle gives BoundingBox.
    A line or polygon with Z, a detected M ordinate, a polygon that
    is not a rectangle or an out-of-range coordinate raises
    InvalidGeometryError. Other geometry types raise TypeError.

    >>> from shapely.geometry import Point
    >>> from loxodrome.ext.shapely import from_shapely
    >>> from_shapely(Point(120, 4)).to_tuple()
    (4.0, 120.0)
    """
    if getattr(geometry, "has_m", False):
        raise InvalidGeometryError("An M coordinate is not a height.")
    if isinstance(geometry, ShapelyPoint):
        latitude: float = float(geometry.y)
        longitude: float = float(geometry.x)
        coords = _coordinates(geometry)
        if coords.shape[1] == 3:
            return Point3D(latitude, longitude, float(coords[0, 2]))
        return Point(latitude, longitude)

    if isinstance(geometry, ShapelyLineString):
        vertices = _coordinates(geometry)
        if vertices.shape[1] == 3:
            raise InvalidGeometryError("3D LineStrings are not supported; drop Z or flatten before converting.")
        return LineString([(float(lat), float(lon)) for lon, lat in vertices])

    if isinstance(geometry, ShapelyPolygon):
        if _coordinates(geometry).shape[1] == 3:
            raise InvalidGeometryError("A bounding box cannot keep polygon heights.")
        min_lon, min_lat, max_lon, max_lat = geometry.bounds
        rectangle = shapely_box(min_lon, min_lat, max_lon, max_lat)
        if not geometry.equals(rectangle):
            raise InvalidGeometryError("Only axis-aligned rectangular polygons can be converted to BoundingBox.")
        return BoundingBox(float(min_lat), float(max_lat), float(min_lon), float(max_lon))

    raise TypeError(
        "from_shapely expects shapely.geometry.Point (2D/3D) or a rectangular shapely.geometry.Polygon, "
        f"got {type(geometry).__name__}",
    )


def _coordinates(geometry: Any) -> Any:
    # Older GEOS can report XY when the first Z is NaN. Asking for Z
    # recovers later heights, but also pads real XY with NaNs.
    coords = shapely.get_coordinates(geometry, include_z=True)
    if shapely.get_coordinate_dimension(geometry) == 2 and np.isnan(coords[:, 2]).all():
        return coords[:, :2]
    return coords
