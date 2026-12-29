from __future__ import annotations

import math
import sys

import pytest

from loxodrome import (
    BoundingBox,
    Ellipsoid,
    InvalidGeometryError,
    LineString,
    Point,
    Point3D,
    _loxodrome_rs,
    ops,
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


def test_largest_finite_axes_are_valid() -> None:
    radius = sys.float_info.max
    assert Ellipsoid(radius, radius).to_tuple() == (radius, radius)


@pytest.mark.parametrize("step", [0.0, -1.0, math.nan, math.inf, -math.inf])
def test_every_enabled_step_must_be_finite_and_positive(step: float) -> None:
    line = LineString([(0, 0), (0, 1)])
    for field, length, angle in [
        ("max_segment_length_m", step, None),
        ("max_segment_angle_deg", 100.0, step),
        ("max_segment_length_m and max_segment_angle_deg", step, step),
    ]:
        with pytest.raises(InvalidGeometryError) as error:
            line.densify(length, angle)
        assert str(error.value) == (
            f"invalid {field}. Each step must be finite and positive. Samples must fit sample_cap=50000"
        )
        with pytest.raises(InvalidGeometryError) as settings:
            _loxodrome_rs.DensificationOptions(length, angle)
        assert str(settings.value) == str(error.value)
        assert line.densify(100.0, None if angle is None else 1.0)


def test_a_collapsed_arc_still_needs_one_sample() -> None:
    line = LineString([(90, 0), (90, 10)])
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(sample_cap=0)
    assert str(error.value) == "sample_cap=0 cannot hold the minimum of 1 sample"
    assert line.densify(sample_cap=1) == [Point(90, 0)]
    part = _loxodrome_rs.LineString(line.to_tuple())
    options = _loxodrome_rs.DensificationOptions(sample_cap=1)
    with pytest.raises(InvalidGeometryError, match="part 1"):
        _loxodrome_rs.hausdorff_polyline([part, part], [part], options)


def test_missing_steps_do_not_suggest_defaults_that_exceed_the_cap() -> None:
    line = LineString([(0, 0), (0, 1)])
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(None, None, 2)
    assert str(error.value) == (
        "at least one finite positive step is required (max_segment_length_m or max_segment_angle_deg). "
        "Samples must fit sample_cap=2"
    )
    assert line.densify(None, 180.0, 2) == [Point(0, 0), Point(0, 1)]


def test_cap_failure_keeps_the_part_even_when_samples_cannot_be_stored() -> None:
    pole = _loxodrome_rs.LineString([(90, 0), (90, 10)])
    line = _loxodrome_rs.LineString([(0, 0), (0, 1)])
    options = _loxodrome_rs.DensificationOptions(1e-14, None, 1)
    with pytest.raises(InvalidGeometryError, match=r"sample_cap=1 .*part 1 exceeds the cap first"):
        _loxodrome_rs.hausdorff_polyline([pole, line], [pole], options)


@pytest.mark.parametrize(
    ("length", "angle", "cap"),
    [
        (1e-14, None, 1),
        (1e-14, None, 2),
        (2e-14, None, 2),
        (1e-14, sys.float_info.max, 2),
        (1e-300, None, 2),
        (1e-300, None, 2 * sys.maxsize + 1),
    ],
)
def test_impossible_sample_counts_fail_before_allocation(length: float, angle: float | None, cap: int) -> None:
    line = LineString([(0, 0), (0, 1)])
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(length, angle, cap)
    part = _loxodrome_rs.LineString([(0, 0), (0, 1), (0, 0)])
    options = _loxodrome_rs.DensificationOptions(length, angle, cap)
    with pytest.raises(InvalidGeometryError) as multi:
        _loxodrome_rs.hausdorff_polyline([part], [part], options)
    if cap < 2 * sys.maxsize + 1:
        assert str(error.value).startswith(f"sample_cap={cap} cannot hold ")
        assert str(multi.value).startswith(f"sample_cap={cap} cannot hold ")
        assert "part 0 exceeds the cap first" in str(multi.value)
        return
    assert str(error.value) == "too many samples to store at this spacing. Any spacing needs at least 2 samples"
    assert str(multi.value) == (
        "too many samples to store at this spacing for the first input. "
        "Any spacing needs at least 3 samples. The other input may need more."
    )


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


def test_comparisons_stop_at_the_first_failing_input() -> None:
    three = [_loxodrome_rs.LineString([(0, 0), (0, 1), (0, 0)])]
    four = [_loxodrome_rs.LineString([(0, 0), (0, 1)])] * 2
    opts = _loxodrome_rs.DensificationOptions(None, 180, 2)
    with pytest.raises(InvalidGeometryError) as first:
        _loxodrome_rs.chamfer_polyline(three, four, "max", opts)
    assert str(first.value) == (
        "sample_cap=2 cannot hold the minimum of 3 samples for the first input "
        "(part 0 exceeds the cap first). The other input may need more."
    )
    with pytest.raises(InvalidGeometryError) as empty:
        _loxodrome_rs.hausdorff_polyline(three, [], opts)
    assert str(empty.value) == str(first.value)
    bbox = _loxodrome_rs.BoundingBox(10, 20, 10, 20)
    with pytest.raises(_loxodrome_rs.EmptyPointSetError):
        _loxodrome_rs.hausdorff_polyline_clipped(four[:1], three, bbox, opts)
    opts = _loxodrome_rs.DensificationOptions(None, 180, 3)
    with pytest.raises(InvalidGeometryError, match="distinct vertices"):
        _loxodrome_rs.hausdorff_polyline(three, [], opts)
    with pytest.raises(InvalidGeometryError) as later:
        _loxodrome_rs.hausdorff_polyline(three, four, opts)
    assert str(later.value) == (
        "sample_cap=3 cannot hold the minimum of 4 samples for the second input (part 1 exceeds the cap first)"
    )
    assert (
        _loxodrome_rs.hausdorff_polyline(three, four, _loxodrome_rs.DensificationOptions(None, 180, 4)).distance_m == 0
    )


def test_each_comparison_count_covers_just_one_input() -> None:
    pole = _loxodrome_rs.LineString([(90, 0), (90, 10)])
    small = _loxodrome_rs.DensificationOptions(sample_cap=1)
    enough = _loxodrome_rs.DensificationOptions(sample_cap=3)
    for a, b in [([pole] * 2, [pole] * 3), ([pole] * 3, [pole] * 2)]:
        with pytest.raises(InvalidGeometryError) as error:
            _loxodrome_rs.hausdorff_polyline(a, b, small)
        assert str(error.value) == (
            f"sample_cap=1 cannot hold the minimum of {len(a)} samples for the first input "
            "(part 1 exceeds the cap first). The other input may need more."
        )
        with pytest.raises(InvalidGeometryError) as chamfer:
            _loxodrome_rs.chamfer_polyline(a, b, "max", small)
        assert str(chamfer.value) == str(error.value)
        assert _loxodrome_rs.hausdorff_polyline(a, b, enough).distance_m == 0.0
        assert _loxodrome_rs.chamfer_polyline(a, b, "max", enough).distance_m == 0.0

    line = _loxodrome_rs.LineString([(0, 0), (0, 1)])
    with pytest.raises(InvalidGeometryError) as error:
        _loxodrome_rs.chamfer_polyline([pole] * 3, [line], "max", enough)
    assert str(error.value) == (
        "sample_cap=3 cannot hold 1113 samples at this spacing for the second input "
        "(part 0 exceeds the cap first). Any spacing needs at least 2 samples"
    )
    opts = _loxodrome_rs.DensificationOptions(sample_cap=1113)
    assert _loxodrome_rs.chamfer_polyline([pole] * 3, [line], "max", opts).distance_m > 0


def test_boundary_cap_counts_closing_vertices_in_input_order() -> None:
    triangle = [(0.0, 0.0), (0.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
    square = [*triangle[:2], (1.0, 1.0), *triangle[2:]]
    for a, b in [(triangle, square), (square, triangle)]:
        with pytest.raises(InvalidGeometryError) as error:
            ops.hausdorff_polygon_boundary(a, b, max_segment_length_m=None, max_segment_angle_deg=180, sample_cap=1)
        assert str(error.value) == (
            f"sample_cap=1 cannot hold the minimum of {len(a)} samples for the first input "
            "(part 0 exceeds the cap first). The other input may need more."
        )
        assert (
            ops.hausdorff_polygon_boundary(a, b, max_segment_length_m=None, max_segment_angle_deg=180, sample_cap=5) > 0
        )

    six = [square[0], (0.0, 0.5), *square[1:]]
    hole = [(0.2, 0.2), (0.7, 0.2), (0.2, 0.7), (0.2, 0.2)]

    def compare(cap: int) -> float:
        return ops.hausdorff_polygon_boundary(
            six, square, holes_b=[hole], max_segment_length_m=None, max_segment_angle_deg=180, sample_cap=cap
        )

    with pytest.raises(InvalidGeometryError, match="6 samples for the first input .*part 0"):
        compare(5)
    with pytest.raises(InvalidGeometryError, match="9 samples for the second input .*part 1"):
        compare(6)
    assert compare(9) > 0


def test_cap_errors_report_the_count_without_recommending_an_allocation() -> None:
    line = LineString([(0, 0), (0, 1)])
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(100.0, None, 2)
    assert (
        str(error.value)
        == "sample_cap=2 cannot hold 1113 samples at this spacing. Any spacing needs at least 2 samples"
    )
    assert len(line.densify(100.0, None, 1113)) == 1113
    if sys.maxsize > 2**32:
        with pytest.raises(
            InvalidGeometryError,
            match=(
                r"^sample_cap=2 cannot hold 1[0-9]{17} samples at this spacing\. Any spacing needs at least 2 samples$"
            ),
        ):
            line.densify(1e-12, None, 2)
    largest = sys.float_info.max
    with pytest.raises(InvalidGeometryError) as error:
        line.densify(largest, largest, 1)
    assert str(error.value) == "sample_cap=1 cannot hold the minimum of 2 samples"
    assert line.densify(largest, largest, 2) == [Point(0, 0), Point(0, 1)]
    assert line.densify(120_000.0, largest, 2) == [Point(0, 0), Point(0, 1)]
