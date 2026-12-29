"""Independent high precision Cartesian projection for the two map experiments."""

from __future__ import annotations

from typing import Any

from mpmath import mp

mp.dps = 48
M = 10**6


def position(lat: float | mp.mpf, lon: float | mp.mpf) -> mp.matrix:
    """Return high-precision WGS84 coordinates in micrometres."""
    a, b = mp.radians(lat), mp.radians(lon)
    f = 1 / mp.mpf("298.257223563")
    e2 = f * (2 - f)
    radius = 6378137 * M / mp.sqrt(1 - e2 * mp.sin(a) ** 2)
    return mp.matrix([radius * mp.cos(a) * mp.cos(b), radius * mp.cos(a) * mp.sin(b), radius * (1 - e2) * mp.sin(a)])


def project(home: tuple[Any, Any], lat: float | mp.mpf, lon: float | mp.mpf) -> mp.matrix:
    """Resolve the vector onto the tangent plane at home."""
    a, b = map(mp.radians, home)
    axes = mp.matrix([[-mp.sin(b), mp.cos(b), 0], [-mp.sin(a) * mp.cos(b), -mp.sin(a) * mp.sin(b), mp.cos(a)]])
    return axes * (position(lat, lon) - position(*home))
