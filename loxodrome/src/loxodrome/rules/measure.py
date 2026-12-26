"""What can be measured on anything that has a place. The core does it, so a word costs a call."""

from __future__ import annotations

from typing import TYPE_CHECKING

from loxodrome.rules import core
from loxodrome.rules.errors import NoVerdict, SchemaError
from loxodrome.rules.quantities import Length

if TYPE_CHECKING:
    from loxodrome.rules.schema import Area


class Ground:
    """A place on a thing: a drawn position, or one between two of them."""

    __slots__ = ("_n",)

    def __init__(self, number: int) -> None:
        self._n = number

    def distance_to(self, other: Ground) -> Length:
        """Straight from here to there, seen from above."""
        return Length.of_base(core.place_distance(self._n, other._n))


class Place(Ground):
    """A place on a legacy shape with potentially unknown heights."""

    __slots__ = ()

    def height(self) -> Length:
        """Height above zero. Between two positions it is in proportion."""
        height = core.place_height(self._n)
        if height != height:
            raise NoVerdict("missing_height", core.id_of(core.place_thing(self._n)))
        return Length.of_base(height)

    def __repr__(self) -> str:
        return f"place at {core.place_lat_ndeg(self._n) / 1e9:.7f}, {core.place_lon_ndeg(self._n) / 1e9:.7f}"


def position(lat_deg: float, lon_deg: float, east: Length, north: Length) -> tuple[int, int]:
    """Latitude and longitude, in units of 10⁻⁹ degrees, of a place near another one: for a plan in meters."""
    place = core.place_at(lat_deg, lon_deg, 0, east.count("m"), north.count("m"))
    if place < 0:
        raise SchemaError(f"{lat_deg}, {lon_deg} is no place, or beyond 89 degrees north or south")
    found = int(core.place_lat_ndeg(place)), int(core.place_lon_ndeg(place))
    core.begin(-1, -1)
    return found


def area_holds(area: Area, place: Place) -> bool:
    """Whether a place lies in an area."""
    return core.area_holds(area._n, place._n) == 1
