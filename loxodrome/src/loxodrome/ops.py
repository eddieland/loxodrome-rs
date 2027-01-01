"""Stateless geodesic operations backed by the Rust kernels."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from . import _loxodrome_rs
from .geometry import BoundingBox, Ellipsoid, Point, Point3D, Polygon
from .types import Meters

__all__ = (
    "GeodesicResult",
    "HausdorffDirectedWitness",
    "HausdorffWitness",
    "WebMercatorPoint",
    "geodesic_distance",
    "geodesic_distance_on_ellipsoid",
    "geodesic_distance_3d",
    "geodesic_with_bearings",
    "geodesic_with_bearings_on_ellipsoid",
    "hausdorff_directed_3d",
    "hausdorff_directed",
    "hausdorff_3d",
    "hausdorff",
    "hausdorff_directed_clipped_3d",
    "hausdorff_directed_clipped",
    "hausdorff_clipped_3d",
    "hausdorff_clipped",
    "hausdorff_polygon_boundary",
    "web_mercator_project",
    "web_mercator_unproject",
)


@dataclass(frozen=True, slots=True)
class GeodesicResult:
    """Distance in metres and the forward direction at each end.

    Bearings lie in ``[0, 360)`` degrees clockwise from true north. The final
    bearing points along the route at arrival. On the sphere and Earth-like
    ellipsoids, coincident points give three zeros.
    """

    distance_m: Meters
    initial_bearing_deg: float
    final_bearing_deg: float


@dataclass(frozen=True, slots=True)
class HausdorffDirectedWitness:
    """The worst nearest match in one direction.

    `distance_m` is the separation in metres. Use `origin_index` in the source
    and `candidate_index` in the target. Both are zero-based positions in
    the original inputs, before clipping.
    """

    distance_m: Meters
    origin_index: int
    candidate_index: int


@dataclass(frozen=True, slots=True)
class HausdorffWitness:
    """The larger distance in metres, with the worst pair in each direction.

    For `b_to_a`, look up the origin in B and the candidate in A.
    The two directions can have different distances.
    """

    distance_m: Meters
    a_to_b: HausdorffDirectedWitness
    b_to_a: HausdorffDirectedWitness


@dataclass(frozen=True, slots=True)
class WebMercatorPoint:
    """Projected metres in EPSG:3857, x east and y north of 0°, 0°.

    They are stretched by about ``1 / cos(latitude)``. For a distance on
    the ground use :func:`geodesic_distance_on_ellipsoid`.
    """

    x_m: float
    y_m: float


def geodesic_distance(origin: Point, destination: Point) -> Meters:
    """Return the shorter great-circle distance from origin to destination in metres.

    Uses the mean Earth radius. The difference from WGS84 varies with
    latitude and direction. Use :func:`geodesic_distance_on_ellipsoid`
    for an ellipsoidal surface.

    >>> from loxodrome import Point, geodesic_distance
    >>> round(geodesic_distance(Point(0, 0), Point(0, 1)))
    111195
    """
    return float(_loxodrome_rs.geodesic_distance(origin._handle, destination._handle))


def geodesic_distance_on_ellipsoid(
    origin: Point,
    destination: Point,
    ellipsoid: Ellipsoid | None = None,
) -> Meters:
    """Return the shortest surface distance between two Points in metres.

    Omit `ellipsoid` for WGS84. To use another model, give an Ellipsoid
    with both axes in metres. One degree along the equator on WGS84 is
    about 111,319 metres. A negative or non-finite distance from the
    solver raises InvalidDistanceError.
    """
    model = ellipsoid or Ellipsoid.wgs84()
    return float(
        _loxodrome_rs.geodesic_distance_on_ellipsoid(
            origin._handle,
            destination._handle,
            ellipsoid=model._handle,
        )
    )


def geodesic_distance_3d(origin: Point3D, destination: Point3D) -> Meters:
    """Return the straight chord between two Point3D positions in metres.

    Both heights count. On a long journey this line can pass through Earth.
    At either pole, different longitudes at the same height can give
    a tiny positive chord through rounding. For travel on the surface,
    use two Points and a surface distance.
    """
    return float(_loxodrome_rs.geodesic_distance_3d(origin._handle, destination._handle))


def geodesic_with_bearings(origin: Point, destination: Point) -> GeodesicResult:
    """Measure the shorter great-circle arc from origin to destination.

    Return metres and forward bearings in degrees clockwise from north on
    the mean-radius sphere. For the return trip, swap the two Points.
    """
    solution = _loxodrome_rs.geodesic_with_bearings(origin._handle, destination._handle)

    return GeodesicResult(
        distance_m=float(solution.distance_m),
        initial_bearing_deg=float(solution.initial_bearing_deg),
        final_bearing_deg=float(solution.final_bearing_deg),
    )


def geodesic_with_bearings_on_ellipsoid(
    origin: Point,
    destination: Point,
    ellipsoid: Ellipsoid | None = None,
) -> GeodesicResult:
    """Return metres and forward bearings in degrees clockwise from north.

    The route runs from origin to destination on WGS84 unless you supply
    another Ellipsoid. On Earth-like ellipsoids, both bearings are zero for
    coincident points. Extreme flattening can cause an InvalidDistanceError
    even at a single pole.
    """
    model = ellipsoid or Ellipsoid.wgs84()
    solution = _loxodrome_rs.geodesic_with_bearings_on_ellipsoid(
        origin._handle,
        destination._handle,
        ellipsoid=model._handle,
    )

    return GeodesicResult(
        distance_m=float(solution.distance_m),
        initial_bearing_deg=float(solution.initial_bearing_deg),
        final_bearing_deg=float(solution.final_bearing_deg),
    )


def web_mercator_project(point: Point) -> WebMercatorPoint:
    """Project degrees on WGS84 to metres in Web Mercator, EPSG:3857.

    The map ends at ``WEB_MERCATOR_MAX_LATITUDE_DEGREES``, about 85.05°
    north and south. A latitude beyond it raises InvalidLatitudeError.

    >>> from loxodrome import Point, web_mercator_project
    >>> there = web_mercator_project(Point(lat=45, lon=90))
    >>> round(there.x_m), round(there.y_m)
    (10018754, 5621521)
    """
    x_m, y_m = _loxodrome_rs.web_mercator_project(point._handle)
    return WebMercatorPoint(x_m=x_m, y_m=y_m)


def web_mercator_unproject(position: WebMercatorPoint) -> Point:
    """Turn metres in Web Mercator, EPSG:3857, back into a Point in degrees.

    Each coordinate lies within about 20,037,508.34 metres of zero. One that
    is not finite or lies off the map raises InvalidGeometryError.
    """
    return Point._from_handle(_loxodrome_rs.web_mercator_unproject(position.x_m, position.y_m))


def hausdorff_directed(a: Iterable[Point], b: Iterable[Point]) -> HausdorffDirectedWitness:
    """For each point of a, find its nearest point in b. Return the worst pair.

    Use this direction to ask how well b covers a. Only the supplied
    points count. Distances are spherical, in metres. Either input being
    empty raises EmptyPointSetError.
    """
    witness = _loxodrome_rs.hausdorff_directed(
        a=[it._handle for it in a],
        b=[it._handle for it in b],
    )

    return HausdorffDirectedWitness(
        distance_m=float(witness.distance_m),
        origin_index=int(witness.origin_index),
        candidate_index=int(witness.candidate_index),
    )


def hausdorff(a: Iterable[Point], b: Iterable[Point]) -> HausdorffWitness:
    """Measure how far apart two point sets are in metres on the sphere.

    Take the larger of the two directed distances. Only the supplied points
    count, so sample lines first. EmptyPointSetError means a or b was empty.

    >>> from loxodrome import Point, hausdorff
    >>> a, b = Point(0, 0), Point(0, 1)
    >>> match = hausdorff([a, b], [a])
    >>> match.a_to_b.origin_index, match.b_to_a.distance_m
    (1, 0.0)
    """
    witness = _loxodrome_rs.hausdorff(
        a=[it._handle for it in a],
        b=[it._handle for it in b],
    )

    return HausdorffWitness(
        distance_m=float(witness.distance_m),
        a_to_b=HausdorffDirectedWitness(
            distance_m=float(witness.a_to_b.distance_m),
            origin_index=int(witness.a_to_b.origin_index),
            candidate_index=int(witness.a_to_b.candidate_index),
        ),
        b_to_a=HausdorffDirectedWitness(
            distance_m=float(witness.b_to_a.distance_m),
            origin_index=int(witness.b_to_a.origin_index),
            candidate_index=int(witness.b_to_a.candidate_index),
        ),
    )


def hausdorff_directed_clipped(
    a: Iterable[Point],
    b: Iterable[Point],
    bounding_box: BoundingBox,
) -> HausdorffDirectedWitness:
    """Find the worst nearest match from a to b inside the box.

    Filter both inputs before measuring spherical distances in metres.
    Indices refer to the original inputs. An empty side after clipping
    raises EmptyPointSetError.
    """
    witness = _loxodrome_rs.hausdorff_directed_clipped(
        [it._handle for it in a],
        [it._handle for it in b],
        bounding_box._handle,
    )

    return HausdorffDirectedWitness(
        distance_m=float(witness.distance_m),
        origin_index=int(witness.origin_index),
        candidate_index=int(witness.candidate_index),
    )


def hausdorff_clipped(a: Iterable[Point], b: Iterable[Point], bounding_box: BoundingBox) -> HausdorffWitness:
    """Compare both directions after clipping a and b to the same box.

    Return spherical metres and indices in the original inputs. If
    either side has no points in the box, raise EmptyPointSetError.
    """
    witness = _loxodrome_rs.hausdorff_clipped(
        [it._handle for it in a],
        [it._handle for it in b],
        bounding_box._handle,
    )

    return HausdorffWitness(
        distance_m=float(witness.distance_m),
        a_to_b=HausdorffDirectedWitness(
            distance_m=float(witness.a_to_b.distance_m),
            origin_index=int(witness.a_to_b.origin_index),
            candidate_index=int(witness.a_to_b.candidate_index),
        ),
        b_to_a=HausdorffDirectedWitness(
            distance_m=float(witness.b_to_a.distance_m),
            origin_index=int(witness.b_to_a.origin_index),
            candidate_index=int(witness.b_to_a.candidate_index),
        ),
    )


def hausdorff_directed_3d(a: Iterable[Point3D], b: Iterable[Point3D]) -> HausdorffDirectedWitness:
    """Find the worst nearest match from a to b using straight chords in metres.

    Both heights count. An empty input raises EmptyPointSetError.
    """
    witness = _loxodrome_rs.hausdorff_directed_3d(
        a=[it._handle for it in a],
        b=[it._handle for it in b],
    )

    return HausdorffDirectedWitness(
        distance_m=float(witness.distance_m),
        origin_index=int(witness.origin_index),
        candidate_index=int(witness.candidate_index),
    )


def hausdorff_3d(a: Iterable[Point3D], b: Iterable[Point3D]) -> HausdorffWitness:
    """Return the larger of the two directed chord distances in metres.

    Use Point3D values with a common height datum in both sets.
    An empty a or b raises EmptyPointSetError.
    """
    witness = _loxodrome_rs.hausdorff_3d(
        a=[it._handle for it in a],
        b=[it._handle for it in b],
    )

    return HausdorffWitness(
        distance_m=float(witness.distance_m),
        a_to_b=HausdorffDirectedWitness(
            distance_m=float(witness.a_to_b.distance_m),
            origin_index=int(witness.a_to_b.origin_index),
            candidate_index=int(witness.a_to_b.candidate_index),
        ),
        b_to_a=HausdorffDirectedWitness(
            distance_m=float(witness.b_to_a.distance_m),
            origin_index=int(witness.b_to_a.origin_index),
            candidate_index=int(witness.b_to_a.candidate_index),
        ),
    )


def hausdorff_directed_clipped_3d(
    a: Iterable[Point3D],
    b: Iterable[Point3D],
    bounding_box: BoundingBox,
) -> HausdorffDirectedWitness:
    """Clip a and b by latitude and longitude, then measure from a to b.

    Use straight chords in metres, including height, for nearest matches.
    An empty side after clipping raises EmptyPointSetError.
    """
    witness = _loxodrome_rs.hausdorff_directed_clipped_3d(
        [it._handle for it in a],
        [it._handle for it in b],
        bounding_box._handle,
    )

    return HausdorffDirectedWitness(
        distance_m=float(witness.distance_m),
        origin_index=int(witness.origin_index),
        candidate_index=int(witness.candidate_index),
    )


def hausdorff_clipped_3d(a: Iterable[Point3D], b: Iterable[Point3D], bounding_box: BoundingBox) -> HausdorffWitness:
    """Compare both directions by chord distance in metres within the box.

    Height affects distance only. The box filters both inputs by latitude
    and longitude. An empty side after clipping raises EmptyPointSetError.
    """
    witness = _loxodrome_rs.hausdorff_clipped_3d(
        [it._handle for it in a],
        [it._handle for it in b],
        bounding_box._handle,
    )

    return HausdorffWitness(
        distance_m=float(witness.distance_m),
        a_to_b=HausdorffDirectedWitness(
            distance_m=float(witness.a_to_b.distance_m),
            origin_index=int(witness.a_to_b.origin_index),
            candidate_index=int(witness.a_to_b.candidate_index),
        ),
        b_to_a=HausdorffDirectedWitness(
            distance_m=float(witness.b_to_a.distance_m),
            origin_index=int(witness.b_to_a.origin_index),
            candidate_index=int(witness.b_to_a.candidate_index),
        ),
    )


def hausdorff_polygon_boundary(
    exterior_a: Sequence[Point | tuple[float, float]],
    exterior_b: Sequence[Point | tuple[float, float]],
    *,
    holes_a: Sequence[Sequence[Point | tuple[float, float]]] | None = None,
    holes_b: Sequence[Sequence[Point | tuple[float, float]]] | None = None,
    max_segment_length_m: float | None = 100.0,
    max_segment_angle_deg: float | None = 0.1,
    sample_cap: int = 50_000,
) -> float:
    """Estimate the symmetric distance between sampled boundaries in metres.

    Give two closed exteriors and their respective holes as for Polygon.
    All rings contribute. The result depends on the sample spacing, even
    for the same outline. Supply a positive arc length in metres, a central
    angle in degrees or both. The tighter bound controls each segment.
    Use finite positive steps. The cap covers all rings of one polygon,
    including closing vertices. If the first polygon exceeds the cap,
    its count says nothing about the second polygon, which may need more.
    Invalid rings, invalid steps and counts above the cap raise
    InvalidGeometryError. Return only the distance.
    """
    polygon_a = Polygon(exterior_a, holes_a)
    polygon_b = Polygon(exterior_b, holes_b)

    return float(
        _loxodrome_rs.hausdorff_polygon_boundary(
            polygon_a._handle,
            polygon_b._handle,
            max_segment_length_m,
            max_segment_angle_deg,
            int(sample_cap),
        )
    )
