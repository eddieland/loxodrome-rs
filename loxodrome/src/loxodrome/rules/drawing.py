"""Geometry values of the park schema."""

from typing import override

from loxodrome.rules import core
from loxodrome.rules.errors import NoVerdict
from loxodrome.rules.measure import Ground
from loxodrome.rules.quantities import AreaSize, Length


class Surveyed(Ground):
    """A vertex with a measured height."""

    def height_um(self) -> int:
        """Return whole micrometres. A missing reading raises NoVerdict."""
        height = core.vertex_height(self._n, 1)
        if height != height:
            raise NoVerdict("missing_height", core.id_of(core.place_thing(self._n)))
        return int(height)


class Geometry:
    """A view issued for a named property in this judgement."""

    def __init__(self, owner: int, column: int) -> None:
        survey = {GeoLine: 0, GeoLineZ: 1, GeoLineMaybeZ: 2, GeoPoint: 3, GeoPolygon: 4}[type(self)]
        self._n = core.geometry_of(owner, column, survey)


class GeoPoint(Geometry):
    """One named point property. Use `place()` for a pin on a measurement."""

    def place(self) -> Ground:
        """The point itself."""
        return Ground(core.geometry_vertex(self._n, 0))


class GeoLine(Geometry):
    """An ordered path read from a named property. Distances ignore height."""

    def length(self) -> Length:
        """Seen from above."""
        return Length.of_base(core.geometry_length(self._n))

    def start(self) -> Ground:
        """Its first vertex."""
        return Ground(core.geometry_vertex(self._n, 0))

    def end(self) -> Ground:
        """Its last vertex."""
        return Ground(core.geometry_vertex(self._n, -1))


class _Survey(GeoLine):
    def knows_height(self, place: Ground) -> bool:
        """Whether this survey can give a height here, including between vertices."""
        return core.knows_height(self._n, place._n) == 1

    def height_at(self, place: Ground) -> Length:
        """Interpolate the height on this survey as a Length.

        A missing required sample raises NoVerdict with reason `missing_height`.
        Use `knows_height` to check before reading.
        """
        height = core.geometry_height(self._n, place._n)
        if height != height:
            raise NoVerdict("missing_height", core.id_of(core.place_thing(place._n)))
        return Length.of_base(height)


class GeoLineZ(_Survey):
    """A named line with heights throughout, read from a generated property.

    Use `height_at` between vertices and `height_um` on a surveyed end.
    """

    @override
    def start(self) -> Surveyed:
        """Its first vertex."""
        return Surveyed(core.geometry_vertex(self._n, 0))

    @override
    def end(self) -> Surveyed:
        """Its last vertex."""
        return Surveyed(core.geometry_vertex(self._n, -1))


class MaybeSurveyed(Ground):
    """A vertex with an optional height."""

    def height_um(self) -> int | None:
        """Return whole micrometres or None when the vertex lacks a height."""
        h = core.vertex_height(self._n, 2)
        return None if h != h else int(h)


class GeoLineMaybeZ(_Survey):
    """A named line with optional heights.

    Use `knows_height` before interpolation when a missing observation
    should let the rule take another path.
    """

    @override
    def start(self) -> MaybeSurveyed:
        """Its first vertex."""
        return MaybeSurveyed(core.geometry_vertex(self._n, 0))

    @override
    def end(self) -> MaybeSurveyed:
        """Its last vertex."""
        return MaybeSurveyed(core.geometry_vertex(self._n, -1))


class GeoPolygon(Geometry):
    """One shell. It closes automatically and includes its boundary."""

    def holds(self, place: Ground) -> bool:
        """Including all rims."""
        return core.geometry_holds(self._n, place._n) == 1

    def size(self) -> AreaSize:
        """Return the plan area without rounding the measurement."""
        return AreaSize.of_base(self.square_meters() * 100.0)

    def square_meters(self) -> float:
        """The area in plan."""
        return core.geometry_size(self._n)
