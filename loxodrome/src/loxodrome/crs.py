"""Projected coordinate reference systems, from degrees to map metres and back."""

from __future__ import annotations

from dataclasses import dataclass

from . import _loxodrome_rs
from .errors import UnsupportedCrsError
from .geometry import Point

__all__ = ("ProjectedCrs", "ProjectedPoint")


@dataclass(frozen=True, slots=True)
class ProjectedPoint:
    """A place on a projected map in metres, x east and y north.

    Every ProjectedCrs uses this order and unit, whatever its EPSG entry says.
    For metres from a file, name their map, as in
    ``ProjectedPoint(x_m, y_m, ProjectedCrs.web_mercator())``. Metres of two
    maps never compare equal. Maps stretch the ground. For a distance, give
    the degrees to :func:`geodesic_distance_on_ellipsoid`.
    """

    x_m: float
    y_m: float
    crs: ProjectedCrs

    def unproject(self) -> Point:
        """Turn the metres back into degrees on the datum of their CRS.

        A coordinate that is not finite or lies off the map raises OutsideCrsError.
        """
        return Point._from_handle(self.crs._handle.unproject(self.x_m, self.y_m))


class ProjectedCrs:
    """A map projection with all its numbers, and the datum of its degrees.

    >>> from loxodrome import Point, ProjectedCrs
    >>> there = ProjectedCrs.from_epsg(3857).project(Point(lat=45, lon=90))
    >>> round(there.x_m), round(there.y_m)
    (10018754, 5621521)
    >>> round(there.unproject().lat, 9)
    45.0
    """

    __slots__ = ("_handle",)
    _handle: _loxodrome_rs.ProjectedCrs

    def __init__(self) -> None:
        """Refuse a CRS without a definition."""
        raise TypeError("use ProjectedCrs.web_mercator() or ProjectedCrs.from_epsg(code)")

    @classmethod
    def _from_handle(cls, handle: _loxodrome_rs.ProjectedCrs) -> ProjectedCrs:
        instance = cls.__new__(cls)
        instance._handle = handle
        return instance

    @classmethod
    def web_mercator(cls) -> ProjectedCrs:
        """Return the square map of the web, EPSG:3857, from degrees on WGS84.

        It ends at about 85.05° north and south. Lengths grow by about
        ``1 / cos(latitude)``.
        """
        return cls._from_handle(_loxodrome_rs.ProjectedCrs.web_mercator())

    @classmethod
    def from_epsg(cls, code: int) -> ProjectedCrs:
        """Look up a code of the EPSG registry. Only 3857 is built so far.

        Any other code raises UnsupportedCrsError.
        """
        try:
            return cls._from_handle(_loxodrome_rs.ProjectedCrs.from_epsg(code))
        except OverflowError:
            raise UnsupportedCrsError(f"EPSG:{code} is no code of the registry") from None

    @property
    def epsg(self) -> int | None:
        """Return the EPSG code, or None for a CRS that has none."""
        return self._handle.epsg

    def project(self, point: Point) -> ProjectedPoint:
        """Turn degrees on the datum of this CRS into metres.

        A place off the map raises OutsideCrsError. Nothing is moved to the edge.
        """
        x_m, y_m = self._handle.project(point._handle)
        return ProjectedPoint(x_m=x_m, y_m=y_m, crs=self)

    def __repr__(self) -> str:
        """Return the code and name."""
        return f"<ProjectedCrs {self._handle}>"

    def __eq__(self, other: object) -> bool:
        """Check whether both are the same map."""
        if not isinstance(other, ProjectedCrs):
            return NotImplemented
        return self._handle == other._handle

    def __hash__(self) -> int:
        """Hash the name, which equal maps share, so a ProjectedPoint can be a key."""
        return hash(str(self._handle))
