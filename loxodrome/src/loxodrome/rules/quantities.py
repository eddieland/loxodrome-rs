"""Numbers with a unit.

A quantity is kept in one base unit, whatever unit it came in, so quantities of
one kind add and compare without a thought about units, and different kinds do
not mix. A schema adds its own kind in three lines:

    class Weight(Quantity):
        "How heavy something is."
        units = {"g": 1, "kg": 1_000}
"""

from __future__ import annotations

from typing import ClassVar, TypeVar

from loxodrome.rules.errors import SchemaError

_Own = TypeVar("_Own", bound="Quantity")


class Quantity:
    """A number with a unit. Subclass it, and list the units."""

    #: What each unit is in the base unit. The base unit has 1. What data brings
    #: and what a rule writes are rounded to whole base units, so that 30 ft is
    #: 30 ft on both sides. Take a small one.
    units: ClassVar[dict[str, float]] = {}

    __slots__ = ("_base", "_was_rounded")
    _base: float
    _was_rounded: bool

    def __init__(self, count: float, unit: str) -> None:
        factor = self.factor(unit)
        self._base = float(whole(count * factor))
        # A length used as an example height must reproduce the input.
        self._was_rounded = self._base / factor != count

    @classmethod
    def of_base(cls: type[_Own], count: float) -> _Own:
        """A quantity from a number of base units."""
        made = cls.__new__(cls)
        made._base = count
        made._was_rounded = False
        return made

    def _made(self: _Own, count: float, rounded: bool = False) -> _Own:
        made = self.of_base(count)
        made._was_rounded = self._was_rounded or rounded
        return made

    @classmethod
    def factor(cls, unit: str) -> float:
        """What one of this unit is in the base unit."""
        try:
            return cls.units[unit]
        except KeyError:
            known = ", ".join(cls.units)
            raise SchemaError(f"{cls.__name__} has no unit {unit!r}. It has: {known}") from None

    def count(self, unit: str) -> float:
        """How many of this unit."""
        return self._base / self.factor(unit)

    def rounded(self: _Own, unit: str) -> _Own:
        """To whole units, half away from zero."""
        return self.of_base(whole(self.count(unit)) * self.factor(unit))

    def _need(self, other: object, doing: str) -> None:
        if type(other) is not type(self):
            plain = isinstance(other, (int, float)) and other == 0
            hint = f"write `sum(values, {type(self).__name__}(0, …))`" if plain else "both need the same kind of unit"
            raise TypeError(f"cannot {doing} {self!r} and {other!r}: {hint}")

    def __add__(self: _Own, other: _Own) -> _Own:
        self._need(other, "add")
        return self._made(self._base + other._base, other._was_rounded)

    def __radd__(self: _Own, other: _Own) -> _Own:
        self._need(other, "add")
        return self._made(other._base + self._base, other._was_rounded)

    def __sub__(self: _Own, other: _Own) -> _Own:
        self._need(other, "subtract")
        return self._made(self._base - other._base, other._was_rounded)

    def __mul__(self: _Own, times: float) -> _Own:
        return self._made(self._base * times)

    __rmul__ = __mul__

    def __truediv__(self: _Own, parts: float) -> _Own:
        return self._made(self._base / parts)

    def part_of(self: _Own, whole: _Own) -> float:
        """This as a part of another, such as 0.5. 0 of nothing."""
        self._need(whole, "divide")
        return self._base / whole._base if whole._base else 0.0

    def __abs__(self: _Own) -> _Own:
        return self._made(abs(self._base))

    def __eq__(self, other: object) -> bool:
        self._need(other, "compare")
        return self._base == other._base  # type: ignore[attr-defined, no-any-return]

    def __lt__(self: _Own, other: _Own) -> bool:
        self._need(other, "compare")
        return self._base < other._base

    def __le__(self: _Own, other: _Own) -> bool:
        self._need(other, "compare")
        return self._base <= other._base

    def __gt__(self: _Own, other: _Own) -> bool:
        self._need(other, "compare")
        return self._base > other._base

    def __ge__(self: _Own, other: _Own) -> bool:
        self._need(other, "compare")
        return self._base >= other._base

    def __hash__(self) -> int:
        return hash(self._base)

    def __bool__(self) -> bool:
        raise TypeError(f"{self!r} is neither true nor false: compare it with another {type(self).__name__}")

    def __repr__(self) -> str:
        # The unit in which it is shortest to read, and of equally short ones the largest.
        said = {unit: f"{self.count(unit):g}" for unit in self.units}
        unit = min(said, key=lambda unit: (len(said[unit]), -self.units[unit]))
        return f"{said[unit]} {unit}"


class Length(Quantity):
    """A length. `mm(300)`, `meters(1.5)` or `Length(7, "ft")`."""

    units = {"um": 1, "mm": 1e3, "cm": 1e4, "m": 1e6, "km": 1e9, "in": 25_400, "ft": 304_800}

    __slots__ = ()


def mm(count: float) -> Length:
    """A length in millimeters."""
    return Length(count, "mm")


def meters(count: float) -> Length:
    """A length in meters."""
    return Length(count, "m")


def whole(count: float) -> int:
    """The nearest whole number, half away from zero. A report shows this, and limits are compared with it."""
    near = int(count)
    apart = count - near
    return near + (apart >= 0.5) - (apart <= -0.5)
