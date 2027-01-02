"""Measure distances, bearings and polygon boundaries on Earth.

Use latitude first in degrees. Map rows for `loxodrome.rules` use the other
order and a different scale, longitude first in integer nanodegrees.
"""

from __future__ import annotations

from typing import Final

from . import _loxodrome_rs
from .crs import ProjectedCrs, ProjectedPoint
from .errors import (
    EmptyPointSetError,
    GeodistError,
    InvalidAltitudeError,
    InvalidBoundingBoxError,
    InvalidDistanceError,
    InvalidEllipsoidError,
    InvalidGeometryError,
    InvalidLatitudeError,
    InvalidLongitudeError,
    InvalidRadiusError,
    OutsideCrsError,
    UnsupportedCrsError,
)
from .geometry import BoundingBox, Ellipsoid, LineString, Point, Point3D, Polygon
from .ops import (
    GeodesicResult,
    HausdorffDirectedWitness,
    HausdorffWitness,
    geodesic_distance,
    geodesic_distance_3d,
    geodesic_distance_on_ellipsoid,
    geodesic_with_bearings,
    geodesic_with_bearings_on_ellipsoid,
    hausdorff,
    hausdorff_3d,
    hausdorff_clipped,
    hausdorff_clipped_3d,
    hausdorff_directed,
    hausdorff_directed_3d,
    hausdorff_directed_clipped,
    hausdorff_directed_clipped_3d,
    hausdorff_polygon_boundary,
)

#: Mean radius of Earth in metres used for spherical distances.
EARTH_RADIUS_METERS: Final[float] = float(_loxodrome_rs.EARTH_RADIUS_METERS)

__all__ = (
    "EARTH_RADIUS_METERS",
    "GeodistError",
    "InvalidGeometryError",
    "InvalidLatitudeError",
    "InvalidLongitudeError",
    "InvalidAltitudeError",
    "InvalidDistanceError",
    "InvalidRadiusError",
    "InvalidEllipsoidError",
    "InvalidBoundingBoxError",
    "EmptyPointSetError",
    "UnsupportedCrsError",
    "OutsideCrsError",
    "BoundingBox",
    "Ellipsoid",
    "LineString",
    "Point",
    "Point3D",
    "Polygon",
    "ProjectedCrs",
    "ProjectedPoint",
    "GeodesicResult",
    "HausdorffDirectedWitness",
    "HausdorffWitness",
    "geodesic_distance",
    "geodesic_distance_on_ellipsoid",
    "geodesic_distance_3d",
    "geodesic_with_bearings",
    "geodesic_with_bearings_on_ellipsoid",
    "hausdorff",
    "hausdorff_3d",
    "hausdorff_clipped",
    "hausdorff_clipped_3d",
    "hausdorff_directed",
    "hausdorff_directed_3d",
    "hausdorff_directed_clipped",
    "hausdorff_directed_clipped_3d",
    "hausdorff_polygon_boundary",
)
