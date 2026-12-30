"""Study only. Three small types on top of today's `Length`. Nothing here compiles to a module.

A height and a bearing are places, a length and an angle are the steps between
them. A slope is a reading of its own and no plain number.
"""

from __future__ import annotations

from math import floor
from typing import overload

from loxodrome.rules import Length, Quantity

_CIRCLE = 360_000.0


class Angle(Quantity):
    """A turn. Clockwise is positive."""

    units = {"mdeg": 1, "deg": 1000}


class Slope(Quantity):
    """A signed fall over a horizontal run."""

    units = {"mm/m": 1, "pct": 10}

    def over(self, run: Length) -> Length:
        """The fall over this run."""
        return Length.of_base(self._base * run._base / 1000)


def slope(fall: Length, run: Length) -> Slope:
    """Scale before dividing, as on `next/units`."""
    return Slope.of_base(fall._base * 1000 / run._base)


class Height:
    """A place on the vertical, above the one datum of the map."""

    __slots__ = ("_above",)

    def __init__(self, above_datum: Length) -> None:
        self._above = above_datum

    def above_datum(self) -> Length:
        """The only way to a length without a second height."""
        return self._above

    @overload
    def __sub__(self, other: Height) -> Length: ...
    @overload
    def __sub__(self, other: Length) -> Height: ...
    def __sub__(self, other: Height | Length) -> Length | Height:
        if isinstance(other, Height):
            return self._above - other._above
        return Height(self._above - other)

    def __add__(self, up: Length) -> Height:
        return Height(self._above + up)

    # Narrower than Python's, so that both checkers refuse another kind.
    def __eq__(self, other: Height) -> bool:  # type: ignore[override]
        if not isinstance(other, Height):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise TypeError(f"cannot compare {type(self).__name__} and {type(other).__name__}")
        return self._above == other._above

    def __hash__(self) -> int:
        return hash(self._above)

    def __lt__(self, other: Height) -> bool:
        return self._above < other._above

    def __le__(self, other: Height) -> bool:
        return self._above <= other._above


class Bearing:
    """A direction, clockwise from north. It has no order, because a circle has no first point."""

    __slots__ = ("_from_north",)

    def __init__(self, from_north: Angle) -> None:
        count = from_north._base - floor(from_north._base / _CIRCLE) * _CIRCLE
        # Just below zero the sum rounds up to the full circle.
        self._from_north = Angle.of_base(0.0 if count == _CIRCLE else count)

    def from_north(self) -> Angle:
        """In [0, 360) degrees."""
        return self._from_north

    def turn_to(self, after: Bearing) -> Angle:
        """The shorter way round, in (-180, 180] degrees."""
        change = after._from_north._base - self._from_north._base
        if change > _CIRCLE / 2:
            change -= _CIRCLE
        if change <= -_CIRCLE / 2:
            change += _CIRCLE
        return Angle.of_base(change)

    def __add__(self, turn: Angle) -> Bearing:
        return Bearing(self._from_north + turn)

    # Narrower than Python's, so that both checkers refuse another kind.
    def __eq__(self, other: Bearing) -> bool:  # type: ignore[override]
        if not isinstance(other, Bearing):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise TypeError(f"cannot compare {type(self).__name__} and {type(other).__name__}")
        return self._from_north == other._from_north

    def __hash__(self) -> int:
        return hash(self._from_north)


NORTH = Bearing(Angle(0, "deg"))
