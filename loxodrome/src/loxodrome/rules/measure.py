"""What can be measured on anything that has a place. The core does it, so a word costs a call."""

from __future__ import annotations

from math import hypot
from typing import TYPE_CHECKING

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.quantities import AreaSize, Length

if TYPE_CHECKING:
    from loxodrome.rules.drawing import GeoPolygon
    from loxodrome.rules.schema import Area, Thing


class Ground:
    """A vertex or interpolated place on a drawing, valid during one judgement.

    Get it from a drawing. The integer in the constructor is an internal
    handle, unrelated to the coordinates.
    """

    __slots__ = ("_n",)

    def __init__(self, number: int) -> None:
        self._n = number

    def distance_to(self, other: Ground | Thing) -> Length:
        """Return the shortest plan distance to another place or a whole drawing.

        An area includes its interior. Missing geometry can raise NoVerdict.
        Use a place or thing from this judgement. Other types raise TypeError.
        """
        if isinstance(other, Ground):
            return Length.of_base(core.place_distance(self._n, other._n))
        from loxodrome.rules.schema import Thing

        if not isinstance(other, Thing):
            raise TypeError("distance_to takes a place or a thing")
        return _distance(core.distance_to_thing(self._n, other._n))


def _distance(value: float) -> Length:
    if value != value:
        from loxodrome.rules.measurement import Unknown

        raise Unknown("distance_to", core.why())
    return Length.of_base(value)


class Place(Ground):
    """A position on a located thing, suitable for a search or a finding pin.

    Obtain it from the thing, for example `post.place()` or `line.start()`.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return f"place at {core.place_lon_ndeg(self._n) / 1e9:.7f}, {core.place_lat_ndeg(self._n) / 1e9:.7f}"


def position(lon_deg: float, lat_deg: float, east: Length, north: Length) -> tuple[int, int]:
    """Offset a longitude and latitude in degrees by two Length values.

    Positive offsets go east and north. Return integer nanodegrees in map
    order. Use while preparing rows. This resets the current judgement.
    An invalid origin, latitude beyond 89 degrees or offset over 20 km
    raises SchemaError.

    >>> from loxodrome.rules import m, position
    >>> position(1, 2, m(0), m(0))
    (1000000000, 2000000000)
    """
    x, y = east.count("m"), north.count("m")
    place = core.place_at(lat_deg, lon_deg, 0, x, y)
    if place < 0:
        if (distance := hypot(x, y)) > core.MAX_EXTENT_M:
            raise SchemaError(
                f"position() offset {distance} m (east {x} m, north {y} m) exceeds the {core.MAX_EXTENT_M:g} m bound"
            )
        raise SchemaError(f"{lon_deg}, {lat_deg} is no place, or beyond 89 degrees north or south")
    found = int(core.place_lon_ndeg(place)), int(core.place_lat_ndeg(place))
    core.begin(-1, -1)
    return found


def area(polygon: Area | GeoPolygon) -> AreaSize:
    """Return the plan area of a polygon, accounting for holes, without rounding."""
    return AreaSize.of_base(polygon.square_meters() * 100.0)


def area_holds(area: Area, place: Place) -> bool:
    """Whether a place lies in an area."""
    return core.area_holds(area._n, place._n) == 1
