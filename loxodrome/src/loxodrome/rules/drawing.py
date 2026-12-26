"""Geometry values of the experimental layout."""

from loxodrome.rules import core
from loxodrome.rules.measure import Ground
from loxodrome.rules.quantities import Length


class Surveyed(Ground):
    """A vertex with a measured height."""

    def height_um(self) -> int:
        """The recorded whole micrometers."""
        return int(core.place_height(self._n))


class Geometry:
    """A handle to a column value."""

    def __init__(self, number: float) -> None:
        self._n = int(number)


class GeoPoint(Geometry):
    """One position."""

    def place(self) -> Ground:
        """The point itself."""
        return Ground(core.place_on(self._n, 0))


class GeoPointZ(GeoPoint):
    """One surveyed position."""

    def place(self) -> Surveyed:
        """The point itself."""
        return Surveyed(core.place_on(self._n, 0))


class GeoLine(Geometry):
    """One ordered path."""

    def length(self) -> Length:
        """Seen from above."""
        return Length.of_base(core.line_length(self._n))

    def start(self) -> Ground:
        """Its first vertex."""
        return Ground(core.place_on(self._n, 0))

    def end(self) -> Ground:
        """Its last vertex."""
        return Ground(core.place_on(self._n, -1))


class GeoLineZ(GeoLine):
    """One path with heights throughout."""

    def start(self) -> Surveyed:
        """Its first vertex."""
        return Surveyed(core.place_on(self._n, 0))

    def end(self) -> Surveyed:
        """Its last vertex."""
        return Surveyed(core.place_on(self._n, -1))


class MaybeSurveyed(Ground):
    """A vertex with an optional height."""

    def height_um(self) -> int | None:
        """The height when surveyed."""
        h = core.place_height(self._n)
        return None if h != h else int(h)


class GeoLineMaybeZ(GeoLine):
    """The survey can leave out heights."""

    def start(self) -> MaybeSurveyed:
        """Its first vertex."""
        return MaybeSurveyed(core.place_on(self._n, 0))

    def end(self) -> MaybeSurveyed:
        """Its last vertex."""
        return MaybeSurveyed(core.place_on(self._n, -1))


class GeoMultiLine(Geometry):
    """Separate paths."""

    def length(self) -> Length:
        """Sum without the gaps."""
        return Length.of_base(core.line_length(self._n))


class GeoPolygon(Geometry):
    """A shell with any holes."""

    def holds(self, place: Ground) -> bool:
        """Including all rims."""
        return core.area_holds(self._n, place._n) == 1

    def square_meters(self) -> float:
        """The area after taking out holes."""
        return core.area_size(self._n)
