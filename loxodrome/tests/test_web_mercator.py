"""Web Mercator (EPSG:3857) from Python."""

from __future__ import annotations

import math

import pytest
from pytest import approx

from loxodrome import (
    WEB_MERCATOR_MAX_LATITUDE_DEGREES,
    InvalidGeometryError,
    InvalidLatitudeError,
    Point,
    WebMercatorPoint,
    web_mercator_project,
    web_mercator_unproject,
)


def test_projects_to_reference_metres() -> None:
    # From R·λ and R·ln((1 + sin φ) / (1 − sin φ)) / 2 with 50 decimal digits.
    there = web_mercator_project(Point(lat=-33.8688, lon=151.2093))

    assert there.x_m == approx(16_832_542.279_207_34, abs=1e-7)
    assert there.y_m == approx(-4_011_198.647_307_572_3, abs=1e-7)


def test_comes_back_to_the_same_degrees() -> None:
    back = web_mercator_unproject(web_mercator_project(Point(lat=60.0, lon=-120.0)))

    assert isinstance(back, Point)
    assert back.to_tuple() == approx((60.0, -120.0), abs=1e-12)


def test_latitude_limit() -> None:
    edge = web_mercator_project(Point(WEB_MERCATOR_MAX_LATITUDE_DEGREES, 180.0))
    assert edge.y_m == approx(edge.x_m, abs=1e-7)

    for lat in (85.06, -85.06, 90.0):
        with pytest.raises(InvalidLatitudeError, match="off the Web Mercator map"):
            web_mercator_project(Point(lat, 0.0))


@pytest.mark.parametrize("bad", [20_037_509.0, -20_037_509.0, math.inf, math.nan])
def test_metres_off_the_map(bad: float) -> None:
    for position in (WebMercatorPoint(bad, 0.0), WebMercatorPoint(0.0, bad)):
        with pytest.raises(InvalidGeometryError, match="off the Web Mercator map"):
            web_mercator_unproject(position)
