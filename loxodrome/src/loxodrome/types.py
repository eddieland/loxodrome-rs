"""Geodesic typing primitives shared across loxodrome bindings.

Angles are expressed in degrees and distances in meters to match the Rust kernels.
"""

from __future__ import annotations

from typing import TypeAlias

#: North is positive. Give degrees from −90 to 90.
Latitude: TypeAlias = float
#: East is positive. Give degrees from −180 to 180.
Longitude: TypeAlias = float
#: A distance in metres.
Meters: TypeAlias = float
#: A height in metres above the ellipsoid.
AltitudeM = float

#: Geographic point represented as (lat, lon) in degrees.
Point: TypeAlias = tuple[Latitude, Longitude]
#: Geographic point represented as (lat, lon, altitude_m) in degrees/meters.
Point3D: TypeAlias = tuple[Latitude, Longitude, AltitudeM]

#: LineString represented as an ordered list of `(lat, lon)` tuples.
LineString: TypeAlias = list[Point]

#: Bounding box encoded as (min_lat, max_lat, min_lon, max_lon), degrees.
BoundingBox: TypeAlias = tuple[Latitude, Latitude, Longitude, Longitude]

__all__ = (
    "AltitudeM",
    "Latitude",
    "Longitude",
    "Meters",
    "LineString",
    "Point",
    "Point3D",
    "BoundingBox",
)
