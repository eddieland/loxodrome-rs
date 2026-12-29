from __future__ import annotations

import math
import sys

import pytest

from loxodrome import (
    BoundingBox,
    Ellipsoid,
    InvalidEllipsoidError,
    InvalidGeometryError,
    LineString,
    Point,
    Point3D,
    _loxodrome_rs,
)
from loxodrome.geometry import Polygon


def test_point_accepts_numeric_coordinates() -> None:
    point = Point(12.5, -45)

    assert point.lat == 12.5
    assert point.lon == -45.0
    assert tuple(point) == (12.5, -45.0)
    assert point.to_tuple() == (12.5, -45.0)


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (91.0, 0.0),
        (-91.0, 0.0),
        (0.0, 181.0),
        (0.0, -181.0),
    ],
)
def test_point_rejects_out_of_range_coordinates(latitude: float, longitude: float) -> None:
    with pytest.raises(InvalidGeometryError):
        Point(latitude, longitude)


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (math.nan, 0.0),
        (0.0, math.nan),
        (math.inf, 0.0),
        (0.0, -math.inf),
    ],
)
def test_point_rejects_non_finite(latitude: float, longitude: float) -> None:
    with pytest.raises(InvalidGeometryError):
        Point(latitude, longitude)


def test_point_rejects_bool_inputs() -> None:
    with pytest.raises(InvalidGeometryError):
        Point(True, 0.0)

    with pytest.raises(InvalidGeometryError):
        Point(0.0, False)


def test_ellipsoid_accepts_axes_and_wgs84_factory() -> None:
    ellipsoid = Ellipsoid(6_378_137.0, 6_356_752.314_245)
    assert ellipsoid.to_tuple() == (6_378_137.0, 6_356_752.314_245)
    assert Ellipsoid.wgs84() == ellipsoid


@pytest.mark.parametrize(
    ("semi_major", "semi_minor"),
    [
        (math.nan, 6_300_000.0),
        (6_300_000.0, math.inf),
        (0.0, 6_300_000.0),
        (6_300_000.0, -10.0),
        (6_300_000.0, 6_500_000.0),
    ],
)
def test_ellipsoid_rejects_invalid_axes(semi_major: float, semi_minor: float) -> None:
    with pytest.raises(InvalidGeometryError):
        Ellipsoid(semi_major, semi_minor)


def test_point3d_accepts_altitude_and_matches_tuple() -> None:
    point = Point3D(12.5, -45.0, 250.0)

    assert point.lat == 12.5
    assert point.lon == -45.0
    assert point.altitude_m == 250.0
    assert tuple(point) == (12.5, -45.0, 250.0)
    assert point.to_tuple() == (12.5, -45.0, 250.0)


def test_point3d_rejects_non_finite_altitude() -> None:
    with pytest.raises(InvalidGeometryError):
        Point3D(0.0, 0.0, math.nan)

    with pytest.raises(InvalidGeometryError):
        Point3D(0.0, 0.0, math.inf)


def test_point3d_rejects_bool_inputs() -> None:
    with pytest.raises(InvalidGeometryError):
        Point3D(0.0, 0.0, True)


def test_bounding_box_accepts_ordered_coordinates() -> None:
    bbox = BoundingBox(-10.0, 10.0, -20.0, 20.0)
    assert bbox.to_tuple() == (-10.0, 10.0, -20.0, 20.0)


def test_bounding_box_accepts_antimeridian_wrap() -> None:
    bbox = BoundingBox(-5.0, 5.0, 170.0, -170.0)
    assert bbox.to_tuple() == (-5.0, 5.0, 170.0, -170.0)


def test_bounding_box_rejects_invalid_ranges() -> None:
    with pytest.raises(InvalidGeometryError):
        BoundingBox(10.0, -10.0, -20.0, 20.0)


def test_bounding_box_rejects_bool_inputs() -> None:
    with pytest.raises(InvalidGeometryError):
        BoundingBox(True, 10.0, -20.0, 20.0)


def test_polygon_accepts_exterior_and_hole() -> None:
    exterior = [
        (0.0, 0.0),
        (0.0, 1.0),
        (1.0, 1.0),
        (1.0, 0.0),
        (0.0, 0.0),
    ]
    hole = [
        (0.2, 0.2),
        (0.4, 0.2),
        (0.4, 0.4),
        (0.2, 0.4),
        (0.2, 0.2),
    ]

    polygon = Polygon(exterior, [hole])
    exterior_out, holes_out = polygon.to_tuple()
    assert len(exterior_out) == 5
    assert len(holes_out) == 1


def test_linestring_accepts_vertices_and_to_tuple() -> None:
    line = LineString([(0.0, 0.0), (0.0, 1.0)])
    assert len(line) == 2
    assert line.to_tuple() == [(0.0, 0.0), (0.0, 1.0)]


def test_linestring_rejects_degenerate_after_dedup() -> None:
    with pytest.raises(InvalidGeometryError):
        LineString([(0.0, 0.0), (0.0, 0.0)])


def test_linestring_densify_returns_expected_samples() -> None:
    start = (0.0, 0.0)
    end = (0.0, 0.0899)
    line = LineString([start, end])

    samples = line.densify()
    assert len(samples) == 101
    assert samples[0].to_tuple() == start
    assert samples[-1].to_tuple() == pytest.approx(end)


def test_the_whole_hole_must_stay_strictly_inside() -> None:
    shell = [(0, 0), (0, 1), (1, 1), (1, 0), (0, 0)]
    for lon in (2.0, 1.0):
        hole = [(0.2, 0.2), (0.8, 0.2), (0.8, lon), (0.2, 0.2)]
        with pytest.raises(InvalidGeometryError) as error:
            Polygon(shell, [hole])
        assert str(error.value) == "keep hole 1 strictly inside the exterior without touching or crossing it"

    notched = [(0, 0), (0, 3), (3, 3), (3, 2), (1, 2), (1, 1), (3, 1), (3, 0), (0, 0)]
    valid = [(0.1, 0.1), (0.3, 0.1), (0.3, 0.3), (0.1, 0.1)]
    with pytest.raises(InvalidGeometryError, match="keep hole 2 strictly inside"):
        Polygon(notched, [valid, [(0.5, 0.5), (2, 0.5), (2, 2.5), (0.5, 0.5)]])


def test_zero_area_has_no_orientation() -> None:
    line = [(0.2, 0.2), (0.4, 0.4), (0.8, 0.8), (0.2, 0.2)]
    with pytest.raises(InvalidGeometryError, match="draw ring 1 with nonzero area"):
        Polygon([(0, 0), (0, 1), (1, 1), (1, 0), (0, 0)], [line])
    with pytest.raises(InvalidGeometryError, match="draw the exterior ring with nonzero area"):
        Polygon(line)


def test_rejects_an_overflowing_mean_radius() -> None:
    with pytest.raises(InvalidEllipsoidError) as error:
        Ellipsoid(sys.float_info.max, sys.float_info.max)
    assert str(error.value) == "ellipsoid mean radius overflows. Use smaller axes in metres so 2a + b is finite"


@pytest.mark.parametrize("step", [0.0, -1.0, math.nan, math.inf, -math.inf])
def test_every_enabled_step_must_be_finite_and_positive(step: float) -> None:
    line = LineString([(0, 0), (0, 1)])
    for field, length, angle in [("max_segment_length_m", step, None), ("max_segment_angle_deg", 100.0, step)]:
        with pytest.raises(InvalidGeometryError) as error:
            line.densify(length, angle)
        assert str(error.value) == f"set {field} to a finite positive number"
        with pytest.raises(InvalidGeometryError) as settings:
            _loxodrome_rs.DensificationOptions(length, angle)
        assert str(settings.value) == str(error.value)
        assert line.densify(100.0, None if angle is None else 1.0)


def test_a_collapsed_arc_still_needs_one_sample() -> None:
    line = LineString([(90, 0), (90, 10)])
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(sample_cap=0)
    assert str(error.value) == "sample_cap=0 cannot hold 1 sample. Increase sample_cap to at least 1"
    assert line.densify(sample_cap=1) == [Point(90, 0)]
    part = _loxodrome_rs.LineString(line.to_tuple())
    options = _loxodrome_rs.DensificationOptions(sample_cap=1)
    with pytest.raises(InvalidGeometryError, match="part 1"):
        _loxodrome_rs.hausdorff_polyline([part, part], [part], options)


@pytest.mark.parametrize("cap", [2, 2 * sys.maxsize + 1])
def test_impossible_sample_counts_fail_before_allocation(cap: int) -> None:
    line = LineString([(0, 0), (0, 1)])
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(1e-300, None, cap)
    problem = "sample_cap=2 cannot hold the requested samples" if cap == 2 else "too many samples to store"
    assert str(error.value) == f"{problem}. For coarser sampling, use a larger step in each enabled unit"
    part = _loxodrome_rs.LineString([(0, 0), (0, 1), (0, 0)])
    options = _loxodrome_rs.DensificationOptions(1e-300, None, cap)
    with pytest.raises(InvalidGeometryError, match="use a larger step"):
        _loxodrome_rs.hausdorff_polyline([part], [part], options)


def test_sample_count_must_fit_in_a_vector() -> None:
    line = LineString([(0, 0), (0, 1)])
    cap = 2 * sys.maxsize + 1
    with pytest.raises(InvalidGeometryError, match="too many samples to store"):
        line.densify(None, 4.0 / cap, cap)


def test_exact_sides_of_a_sloping_edge() -> None:
    u = 2.0**-53
    a, b, p = (-3, -1), (3, 1), (3 * u, u)
    with pytest.raises(InvalidGeometryError, match="nonzero area"):
        Polygon([a, b, p, a])
    exterior = [a, b, (3, -1), a]
    for lat in (3 * u, 2.5 * u):
        with pytest.raises(InvalidGeometryError, match="keep hole 1 strictly inside"):
            Polygon(exterior, [[(1, -0.5), (1, 0), (lat, u), (1, -0.5)]])
    Polygon(exterior, [[(1, -0.5), (1, 0), (3.5 * u, u), (1, -0.5)]])


def test_a_single_bit_can_decide_area_and_containment() -> None:
    t = (1, 1 + 2.0**-52)
    Polygon([(4, 4), (0, 0), t, (4, 4)])
    Polygon([(0, 0), (0, 4), (4, 4), (0, 0)], [[(0.25, 1), t, (0.25, 2), (0.25, 1)]])
    s = math.ulp(0.0)
    Polygon([(0, 0), (0, s), (s, 0), (0, 0)])


def test_name_the_ring_that_needs_closing() -> None:
    exterior = [(0, 0), (0, 1), (1, 1), (1, 0)]
    hole = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]
    with pytest.raises(InvalidGeometryError) as error:
        Polygon(exterior)
    assert (
        str(error.value)
        == "close the exterior ring by repeating the first vertex after at least three distinct vertices"
    )
    exterior.append(exterior[0])
    with pytest.raises(InvalidGeometryError) as error:
        Polygon(exterior, [hole])
    assert str(error.value) == "close hole 1 by repeating the first vertex after at least three distinct vertices"
    hole.append(hole[0])
    Polygon(exterior, [hole])


def test_cap_advice_covers_the_whole_input() -> None:
    pole = _loxodrome_rs.LineString([(90, 0), (90, 10)])
    parts = [pole] * 3
    with pytest.raises(InvalidGeometryError) as error:
        _loxodrome_rs.hausdorff_polyline(parts, [pole], _loxodrome_rs.DensificationOptions(sample_cap=1))
    assert str(error.value) == (
        "sample_cap=1 cannot hold 3 samples (part 1 exceeds the cap first). Increase sample_cap to at least 3"
    )
    result = _loxodrome_rs.hausdorff_polyline(parts, [pole], _loxodrome_rs.DensificationOptions(sample_cap=3))
    assert result.distance_m == 0.0


def test_a_count_can_fit_in_usize_but_exceed_vector_capacity() -> None:
    line = LineString([(0, 0), (0, 1)])
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(1e-14, None, 2)
    assert (
        str(error.value) == "sample_cap=2 cannot hold the requested samples. "
        "For coarser sampling, use a larger step in each enabled unit"
    )
    assert line.densify(120_000.0, None, 2) == [Point(0, 0), Point(0, 1)]
