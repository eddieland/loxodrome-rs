"""Numbers with a unit.

A quantity is kept in one base unit, whatever unit it came in, so quantities of
one kind add and compare without a thought about units, and different kinds do
not mix. A schema adds its own kind in three lines:

    class Weight(Quantity):
        "How heavy something is."
        units = {"g": 1, "kg": 1_000}
"""

from __future__ import annotations

from dataclasses import dataclass
from math import floor
from typing import ClassVar, Generic, TypeVar, overload

from typing_extensions import Self

from loxodrome.rules.errors import SchemaError

_Own = TypeVar("_Own", bound="Quantity")


@dataclass(frozen=True)
class Unit(Generic[_Own]):
    """A unit of one kind of quantity. Call it or multiply a number by it."""

    kind: type[_Own]
    symbol: str

    def __call__(self, count: float) -> _Own:
        """Make a quantity, rounding once to whole base units."""
        return self.kind(count, self.symbol)

    def __rmul__(self, count: float) -> _Own:
        return self(count)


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

    @classmethod
    def zero(cls) -> Self:
        """Return a typed zero, including for the seed of an empty sum."""
        return cls.of_base(0.0)

    def _symbol(self, unit: str | Unit[Self]) -> str:
        if isinstance(unit, str):
            return unit
        if type(self) is not unit.kind:
            if type(self).__name__ == unit.kind.__name__:
                raise TypeError(f"the schema's {unit.kind.__name__} and the built-in {unit.kind.__name__} cannot mix")
            raise TypeError(f"{unit.symbol} measures {unit.kind.__name__}, not {type(self).__name__}")
        return unit.symbol

    def count(self, unit: str | Unit[Self]) -> float:
        """Return the count in this unit without rounding. Unknown units raise SchemaError."""
        return self._base / self.factor(self._symbol(unit))

    def rounded(self, unit: str | Unit[Self]) -> Self:
        """Return a new quantity rounded to whole units, with halves away from zero.

        For example, `mm(2.5).rounded("mm")` gives 3 mm. An unknown unit
        raises SchemaError.
        """
        factor = self.factor(self._symbol(unit))
        return self.of_base(whole(self._base / factor) * factor)

    def _need(self, other: object, doing: str) -> None:
        if type(other) is not type(self):
            if isinstance(other, Quantity) and type(self).__name__ == type(other).__name__:
                name = type(self).__name__
                raise TypeError(f"the schema's {name} and the built-in {name} cannot mix")
            plain = isinstance(other, (int, float)) and other == 0
            hint = f"use {type(self).__name__}.zero() for zero" if plain else "both need the same kind of unit"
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
        if not isinstance(times, (int, float)):
            return NotImplemented
        return self.of_base(self._base * times)

    def __rmul__(self: _Own, times: float) -> _Own:
        if not isinstance(times, (int, float)):
            return NotImplemented
        return self.of_base(self._base * times)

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
        raise TypeError(f"{self!r} is neither true nor false: compare it with {type(self).__name__}.zero()")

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
    _given: tuple[float, str]

    def __init__(self, count: float, unit: str) -> None:
        super().__init__(count, unit)
        # Preserve a fraction lost at construction for survey examples.
        if self.count(unit) != count:
            self._given = (count, unit)

    # Mypy forbids widening an inherited operator, even when its scalar
    # overload is unchanged. Keep the extra products on Length alone.
    @overload  # type: ignore[override]
    def __mul__(self, times: float) -> Self: ...
    @overload
    def __mul__(self, times: Length) -> AreaSize: ...

    def __mul__(self, times: float | Length) -> Self | AreaSize:
        if isinstance(times, Length):
            return AreaSize.of_base((self._base * times._base) / 1e10)
        return super().__mul__(times)

    @overload  # type: ignore[override]
    def __truediv__(self, parts: float) -> Self: ...
    @overload
    def __truediv__(self, parts: Length) -> float: ...
    @overload
    def __truediv__(self, parts: Duration) -> Speed: ...

    def __truediv__(self, parts: float | Length | Duration) -> Self | float | Speed:
        if isinstance(parts, Length):
            return self._base / parts._base
        if isinstance(parts, Duration):
            return Speed.of_base(self._base / parts._base)
        return super().__truediv__(parts)


class Duration(Quantity):
    """Elapsed time in milliseconds."""

    units = {"ms": 1, "s": 1000}


class AreaSize(Quantity):
    """Plan area in square decimetres. A drawing is an Area."""

    units = {"dm2": 1, "m2": 100}


class Speed(Quantity):
    """Distance per time, in millimetres per second."""

    units = {"mm/s": 1, "m/s": 1000}


class Slope(Quantity):
    """Signed fall per horizontal distance in millimetres per metre."""

    units = {"mm/m": 1, "pct": 10}

    def show(self, unit: Unit[Slope]) -> str:
        """Format a reading for display after judging."""
        count = self.count(unit)
        label = "%" if unit.symbol == "pct" else "mm per m"
        return f"{count:g} {label}"

    def __repr__(self) -> str:
        return self.show(mm_per_m)


class Angle(Quantity):
    """An angle in millidegrees. Clockwise turns are positive."""

    units = {"mdeg": 1, "deg": 1000}

    def bearing(self) -> Angle:
        """Wrap a clockwise direction to [0, 360) degrees."""
        value = self._base - floor(self._base / 360000.0) * 360000.0
        return Angle.of_base(0.0 if value == 360000.0 else value)

    def turn_to(self, after: Angle) -> Angle:
        """Return the shortest turn to another direction in (−180, 180] degrees."""
        self._need(after, "turn between")
        change = after.bearing()._base - self.bearing()._base
        if change > 180000.0:
            change -= 360000.0
        if change <= -180000.0:
            change += 360000.0
        return Angle.of_base(change)


def slope(fall: Length, run: Length) -> Slope:
    """Return the signed slope. A zero run gives an arithmetic gap in a rule."""
    if type(fall) is not Length or type(run) is not Length:
        raise TypeError("slope takes two lengths")
    return Slope.of_base((fall._base * 1000.0) / run._base)


um = Unit(Length, "um")
mm = Unit(Length, "mm")
cm = Unit(Length, "cm")
m = Unit(Length, "m")
meters = m
km = Unit(Length, "km")
ms = Unit(Duration, "ms")
s = Unit(Duration, "s")
seconds = s
dm2 = Unit(AreaSize, "dm2")
m2 = Unit(AreaSize, "m2")
mm_per_s = Unit(Speed, "mm/s")
m_per_s = Unit(Speed, "m/s")
mm_per_m = Unit(Slope, "mm/m")
pct = Unit(Slope, "pct")
mdeg = Unit(Angle, "mdeg")
deg = Unit(Angle, "deg")


def whole(count: float) -> int:
    """The nearest whole number, half away from zero. Exact limits skip this rounding step."""
    near = int(count)
    apart = count - near
    return near + (apart >= 0.5) - (apart <= -0.5)
