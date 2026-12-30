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


class _Threshold:
    """Let Python ask the limit for the reflected comparison."""


class Quantity:
    """A count and its unit, converted to whole base units on construction.

    Define `units` on a subclass. Each factor gives the number of base
    units in one named unit. A half rounds away from zero after binary
    multiplication. An unknown unit raises SchemaError. Arithmetic can
    retain fractions. Adding or comparing different kinds raises TypeError.

    >>> from loxodrome.rules import meters, mm
    >>> (meters(1) + mm(25)).count("mm")
    1025.0
    """

    #: What each unit is in the base unit. The base unit has 1. What data brings
    #: and what a rule writes are rounded to whole base units, so that 30 ft is
    #: 30 ft on both sides. Take a small one.
    units: ClassVar[dict[str, float]] = {}

    __slots__ = ("_base",)
    _base: float

    def __init__(self, count: float, unit: str) -> None:
        self._base = float(whole(count * self.factor(unit)))

    @classmethod
    def of_base(cls: type[_Own], count: float) -> _Own:
        """Use a count already in base units without rounding it."""
        made = cls.__new__(cls)
        made._base = count
        return made

    @classmethod
    def factor(cls, unit: str) -> float:
        """Return the scale to base units. An unknown unit raises SchemaError."""
        try:
            return cls.units[unit]
        except KeyError:
            known = ", ".join(cls.units)
            raise SchemaError(f"{cls.__name__} has no unit {unit!r}. It has: {known}") from None

    def count(self, unit: str) -> float:
        """Return the count in this unit without rounding. Unknown units raise SchemaError."""
        return self._base / self.factor(unit)

    def rounded(self: _Own, unit: str) -> _Own:
        """Return a new quantity rounded to whole units, with halves away from zero.

        For example, `mm(2.5).rounded("mm")` gives 3 mm. An unknown unit
        raises SchemaError.
        """
        return self.of_base(whole(self.count(unit)) * self.factor(unit))

    def _need(self, other: object, doing: str) -> None:
        if type(other) is not type(self):
            plain = isinstance(other, (int, float)) and other == 0
            hint = f"write `sum(values, {type(self).__name__}(0, …))`" if plain else "both need the same kind of unit"
            raise TypeError(f"cannot {doing} {self!r} and {other!r}: {hint}")

    def __add__(self: _Own, other: _Own) -> _Own:
        self._need(other, "add")
        return self.of_base(self._base + other._base)

    def __radd__(self: _Own, other: _Own) -> _Own:
        self._need(other, "add")
        return self.of_base(other._base + self._base)

    def __sub__(self: _Own, other: _Own) -> _Own:
        self._need(other, "subtract")
        return self.of_base(self._base - other._base)

    def __mul__(self: _Own, times: float) -> _Own:
        return self.of_base(self._base * times)

    __rmul__ = __mul__

    def __truediv__(self: _Own, parts: float) -> _Own:
        return self.of_base(self._base / parts)

    def part_of(self: _Own, whole: _Own) -> float:
        """Divide by a quantity of the same kind. The result has no unit.

        A zero denominator gives 0.0. Different kinds raise TypeError.
        Use a separate check if a zero denominator should leave a gap.
        """
        self._need(whole, "divide")
        return self._base / whole._base if whole._base else 0.0

    def __abs__(self: _Own) -> _Own:
        return self.of_base(abs(self._base))

    def __eq__(self, other: object) -> bool:
        self._need(other, "compare")
        return self._base == other._base  # type: ignore[attr-defined, no-any-return]

    def __lt__(self: _Own, other: _Own) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
        self._need(other, "compare")
        return self._base < other._base

    def __le__(self: _Own, other: _Own) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
        self._need(other, "compare")
        return self._base <= other._base

    def __gt__(self: _Own, other: _Own) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
        self._need(other, "compare")
        return self._base > other._base

    def __ge__(self: _Own, other: _Own) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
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
    """Measure a length with the micrometre as base unit.

    Use `um`, `mm`, `cm`, `m`, `km`, `in` or `ft`. For example,
    `Length(1, "ft").count("mm")` gives 304.8. Unknown units raise SchemaError.
    """

    units = {"um": 1, "mm": 1e3, "cm": 1e4, "m": 1e6, "km": 1e9, "in": 25_400, "ft": 304_800}

    __slots__ = ("_given",)
    _given: tuple[float, str]  # pyrefly: ignore[possibly-uninitialized-attribute]

    def __init__(self, count: float, unit: str) -> None:
        super().__init__(count, unit)
        # Preserve a fraction lost at construction for survey examples.
        if self.count(unit) != count:
            self._given = (count, unit)


def mm(count: float) -> Length:
    """Convert millimetres to a Length, rounding to the nearest micrometre."""
    return Length(count, "mm")


def meters(count: float) -> Length:
    """Convert metres to a Length, rounding to the nearest micrometre."""
    return Length(count, "m")


def whole(count: float) -> int:
    """The nearest whole number, half away from zero. Exact limits skip this rounding step."""
    near = int(count)
    apart = count - near
    return near + (apart >= 0.5) - (apart <= -0.5)
