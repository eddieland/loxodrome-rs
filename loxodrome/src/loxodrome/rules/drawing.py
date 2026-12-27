"""Geometry values of the park schema."""

from loxodrome.rules import core
from loxodrome.rules.errors import NoVerdict
from loxodrome.rules.measure import Ground
from loxodrome.rules.quantities import Length


class Surveyed(Ground):
    """A vertex with a measured height."""

    def height_um(self) -> int:
        """The recorded whole micrometers."""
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
    """One position."""

    def place(self) -> Ground:
        """The point itself."""
        return Ground(core.geometry_vertex(self._n, 0))


class GeoLine(Geometry):
    """One ordered path."""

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
        """Interpolate on this survey. An unknown sample leaves a gap."""
        height = core.geometry_height(self._n, place._n)
        if height != height:
            raise NoVerdict("missing_height", core.id_of(core.place_thing(place._n)))
        return Length.of_base(height)


class GeoLineZ(_Survey):
    """One path with heights throughout."""

    def start(self) -> Surveyed:
        """Its first vertex."""
        return Surveyed(core.geometry_vertex(self._n, 0))

    def end(self) -> Surveyed:
        """Its last vertex."""
        return Surveyed(core.geometry_vertex(self._n, -1))


class MaybeSurveyed(Ground):
    """A vertex with an optional height."""

    def height_um(self) -> int | None:
        """The height when surveyed."""
        h = core.vertex_height(self._n, 2)
        return None if h != h else int(h)


class GeoLineMaybeZ(_Survey):
    """The survey can leave out heights."""

    def start(self) -> MaybeSurveyed:
        """Its first vertex."""
        return MaybeSurveyed(core.geometry_vertex(self._n, 0))

    def end(self) -> MaybeSurveyed:
        """Its last vertex."""
        return MaybeSurveyed(core.geometry_vertex(self._n, -1))


class GeoPolygon(Geometry):
    """One shell."""

    def holds(self, place: Ground) -> bool:
        """Including all rims."""
        return core.geometry_holds(self._n, place._n) == 1

    def square_meters(self) -> float:
        """The area in plan."""
        return core.geometry_size(self._n)
