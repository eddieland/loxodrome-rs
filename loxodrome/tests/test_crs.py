"""Projected coordinate reference systems from Python."""

from __future__ import annotations

import math

import pytest
from pytest import approx

from loxodrome import GeodistError, OutsideCrsError, Point, ProjectedCrs, ProjectedPoint, UnsupportedCrsError


def test_projects_to_reference_metres() -> None:
    # From R·λ and R·ln((1 + sin φ) / (1 − sin φ)) / 2 with 50 decimal digits.
    there = ProjectedCrs.web_mercator().project(Point(lat=-33.8688, lon=151.2093))

    assert there.x_m == approx(16_832_542.279_207_34, abs=1e-7)
    assert there.y_m == approx(-4_011_198.647_307_572_3, abs=1e-7)


def test_comes_back_to_the_same_degrees() -> None:
    back = ProjectedCrs.web_mercator().project(Point(lat=60.0, lon=-120.0)).unproject()

    assert isinstance(back, Point)
    assert back.to_tuple() == approx((60.0, -120.0), abs=1e-12)


def test_a_place_keeps_its_crs() -> None:
    web = ProjectedCrs.web_mercator()
    there = web.project(Point(lat=45.0, lon=90.0))

    assert there.crs == web
    named = ProjectedPoint(there.x_m, there.y_m, ProjectedCrs.from_epsg(3857))
    assert named == there
    assert len({named, there}) == 1


def test_finds_a_crs_by_its_code() -> None:
    web = ProjectedCrs.from_epsg(3857)

    assert web == ProjectedCrs.web_mercator()
    assert web.epsg == 3857
    assert repr(web) == "<ProjectedCrs EPSG:3857 (Web Mercator)>"


@pytest.mark.parametrize("code", [0, 4326, 27700, -1, 2**40])
def test_refuses_an_unknown_code(code: int) -> None:
    with pytest.raises(UnsupportedCrsError, match=f"EPSG:{code} "):
        ProjectedCrs.from_epsg(code)


def test_needs_a_definition() -> None:
    with pytest.raises(TypeError, match="from_epsg"):
        ProjectedCrs()


@pytest.mark.parametrize("lat", [85.06, -85.06, 90.0])
def test_degrees_off_the_map(lat: float) -> None:
    with pytest.raises(OutsideCrsError, match="off the map of EPSG:3857") as caught:
        ProjectedCrs.web_mercator().project(Point(lat, 0.0))
    assert isinstance(caught.value, GeodistError)


@pytest.mark.parametrize("bad", [20_037_509.0, -20_037_509.0, math.inf, math.nan])
def test_metres_off_the_map(bad: float) -> None:
    web = ProjectedCrs.web_mercator()
    for position in (ProjectedPoint(bad, 0.0, web), ProjectedPoint(0.0, bad, web)):
        with pytest.raises(OutsideCrsError, match="off the map of EPSG:3857"):
            position.unproject()
