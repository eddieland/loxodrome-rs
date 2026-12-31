"""Numbers with a unit.

A quantity is kept in one base unit, whatever unit it came in, so quantities of
one kind add and compare without a thought about units, and different kinds do
not mix. A schema adds its own kind in three lines:

    class Weight(Quantity):
        "How heavy something is."
        units = {"g": 1, "kg": 1_000}
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from math import isfinite
from typing import ClassVar, Generic, TypeVar, overload, override

from typing_extensions import Never, Self

from loxodrome.rules.errors import SchemaError

_Own = TypeVar("_Own", bound="Quantity")


@dataclass(frozen=True)
class Unit(Generic[_Own]):
    """A unit of one kind of quantity. Call it with a count."""

    kind: type[_Own]
    symbol: str
    #: Whether 0.1.1 had it. These round where `Quantity` does.
    _first: bool = field(default=False, compare=False, repr=False)

    def __call__(self, count: float) -> _Own:
        """Make a quantity of one unit times the count.

        Only `mm` and `meters` can round it, as `Quantity` says.
        """
        return self.kind(count, self.symbol) if self._first else self._exact(count)

    def _exact(self, count: float) -> _Own:
        if self.kind.factor(self.symbol) == 1:
            return self.kind.of_base(count)
        token = _rounds.set(False)
        try:
            return self.kind(count, self.symbol)
        finally:
            _rounds.reset(token)

    def __rmul__(self, count: float) -> _Own:
        if isinstance(count, Quantity):
            word = self.symbol.replace("/", "_per_")
            raise TypeError(f"This is already a {type(count).__name__}, leave out * {word}.")
        return self._exact(count)

    def __mul__(self, other: Never) -> Never:
        raise TypeError("Give each unit a number before multiplying, as in m(5) * m(2).")


_checked_units = ContextVar("checked_units", default=True)
#: Whether the constructors of 0.1.1 round to whole base units, as they did. The
#: style of the rule that runs decides, also in the helpers that it calls.
_rounds = ContextVar("rounds", default=True)
_RANGE = "Keep the magnitude of a quantity below 2^53 base units."


class _NonfiniteQuantity(OverflowError):
    """An ordering key can name the thing whose reading is missing."""


def _checked(value: float) -> float:
    """Every integer strictly inside these bounds is exact in a binary64."""
    if not abs(value) < 2**53 and _checked_units.get():
        if isinstance(value, float) and not isfinite(value):
            raise _NonfiniteQuantity(_RANGE)
        raise OverflowError(_RANGE)
    return float(value)


def _held(count: float, factor: float) -> float:
    """Base units of a count, as `held` in digest/src/units.rs works them out.

    A count that the unit holds in whole base units gives them without the
    last bit of a binary product. Any other count keeps its fraction.
    """
    base = _checked(count * factor)
    near = float(round(base))
    return near if near != base and near / factor == count else base


_Map = TypeVar("_Map", "Length", "Duration", "AreaSize", "Speed", "Slope", "Angle")


class _Threshold:
    """Let Python ask the limit for the reflected comparison."""


def _digits(value: float) -> str:
    """Use the shortest round-tripping digits, including for a fractional base count."""
    return "0" if value == 0 else repr(value).removesuffix(".0")


_HEIGHT_ADVICE = "Subtract two heights for a fall, or write height.above_datum() for the length above the datum."


class _Reading:
    __slots__ = ("_base",)
    _base: float

    def __eq__(self, other: Self) -> bool:  # type: ignore[override]
        self._need(other, "compare")
        return self._base == other._base

    def __hash__(self) -> int:
        return hash(self._base)

    def _need(self, other: object, doing: str) -> None:
        if type(other) is not type(self):
            if isinstance(self, Height) or isinstance(other, Height):
                raise TypeError(_HEIGHT_ADVICE)
            if isinstance(other, Quantity) and type(self).__name__ == type(other).__name__:
                name = type(self).__name__
                raise TypeError(f"the schema's {name} and the built-in {name} cannot mix")
            if isinstance(self, Quantity) and isinstance(other, Quantity):
                names = {type(self).__name__, type(other).__name__}
                if names == {"Length", "Angle"}:
                    raise TypeError("Compare lengths with m(5) and angles with deg(5).")
                if names == {"Length", "AreaSize"}:
                    raise TypeError("Use one side for a length, or compare the area with m2(5).")
            if isinstance(self, Slope) and isinstance(other, (int, float)):
                raise TypeError("Compare a Slope with pct(5) for five percent, or use slope(fall, run).")
            plain = isinstance(self, Quantity) and isinstance(other, (int, float)) and other == 0
            hint = f"use {type(self).__name__}.zero() for zero" if plain else "both need the same kind of unit"
            raise TypeError(f"cannot {doing} {self!r} and {other!r}: {hint}")


class _Ordered(_Reading):
    __slots__ = ()

    def __lt__(self, other: Self) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
        self._need(other, "compare")
        return self._base < other._base

    def __le__(self, other: Self) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
        self._need(other, "compare")
        return self._base <= other._base

    def __gt__(self, other: Self) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
        self._need(other, "compare")
        return self._base > other._base

    def __ge__(self, other: Self) -> bool:
        if isinstance(other, _Threshold):
            return NotImplemented
        self._need(other, "compare")
        return self._base >= other._base


class Quantity(_Ordered):
    """A count and its unit, kept in base units.

    Define `units` on a subclass. Each factor gives the number of base
    units in one named unit. A rule that returns `Result` rounds nothing on
    construction, so a recorded number means the unit times that number. A
    limit rounds, in the way it says. In a rule that returns `Measured`, and
    outside of rules, `mm`, `meters`, `Length` and your own quantities round
    to whole base units, halves away from zero, as in 0.1.1. The kinds that
    came later never round. An unknown unit raises SchemaError. Adding or
    comparing different kinds raises TypeError.

    >>> from loxodrome.rules import m, mm
    >>> (m(1) + mm(25)).count("mm")
    1025.0
    """

    #: What each unit is in the base unit. The base unit has 1. What a map
    #: brings with a unit is rounded to whole base units. Take a small one.
    units: ClassVar[dict[str, float]] = {}

    __slots__ = ()

    def __init__(self, count: float, unit: str) -> None:
        factor = self.factor(unit)
        if _rounds.get() and not isinstance(self, _LATER):
            self._base = float(whole(_checked(count * factor)))
        else:
            self._base = _held(count, factor)

    @classmethod
    def of_base(cls: type[_Own], count: float) -> _Own:
        """Use a count already in base units without rounding it."""
        made = cls.__new__(cls)
        made._base = _checked(count)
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

    @overload
    def count(self, unit: str) -> float: ...
    @overload
    def count(self, unit: Unit[Self]) -> float: ...
    def count(self, unit: str | Unit[Self] | None = None) -> float:
        """Return the count in this unit without rounding. Unknown units raise SchemaError."""
        if unit is None:
            raise TypeError("Give count a unit, as in d.count(mm) for millimetres.")
        return self._base / self.factor(self._symbol(unit))

    def rounded(self, unit: str | Unit[Self]) -> Self:
        """Return a new quantity rounded to whole units, with halves away from zero.

        For example, `mm(2.5).rounded("mm")` gives 3 mm. An unknown unit
        raises SchemaError.
        """
        factor = self.factor(self._symbol(unit))
        return self.of_base(whole(self._base / factor) * factor)

    def __add__(self: _Own, other: _Own) -> _Own:
        if isinstance(self, Length) and isinstance(other, Height):
            return NotImplemented  # pyrefly: ignore[bad-return]
        self._need(other, "add")
        return self.of_base(self._base + other._base)

    def __radd__(self: _Own, other: _Own) -> _Own:
        self._need(other, "add")
        return self.of_base(other._base + self._base)

    def __sub__(self: _Own, other: _Own) -> _Own:
        self._need(other, "subtract")
        return self.of_base(self._base - other._base)

    def __rmul__(self, times: float) -> Self:
        if not isinstance(times, (int, float)):
            return NotImplemented
        return self.of_base(self._base * times)

    __mul__ = __rmul__

    @overload
    def __truediv__(self, parts: float) -> Self: ...
    @overload
    def __truediv__(self: _Map, parts: _Map) -> float: ...

    def __truediv__(self, parts: float | Quantity) -> Self | float:
        if isinstance(parts, Quantity):
            if isinstance(self, Length) and isinstance(parts, Duration):
                return NotImplemented
            self._need(parts, "divide")
            if type(self) not in _BUILTINS:
                raise TypeError("For a schema quantity, write one.part_of(other) for a ratio.")
            return self._base / parts._base
        return self.of_base(self._base / parts)

    def __rtruediv__(self, number: Never) -> object:
        raise self._inverse()

    def _inverse(self) -> TypeError:
        name = type(self).__name__
        return TypeError(
            f"A number divided by {name} gives an inverse unit. Divide two quantities of the same kind for a ratio."
        )

    def part_of(self: _Own, whole: _Own) -> float:
        """Divide by a quantity of the same kind. The result has no unit.

        A zero denominator gives 0.0. Different kinds raise TypeError.
        Use a separate check if a zero denominator should leave a gap.
        """
        self._need(whole, "divide")
        return self._base / whole._base if whole._base else 0.0

    def __abs__(self: _Own) -> _Own:
        return self.of_base(abs(self._base))

    def __bool__(self) -> bool:
        raise TypeError(f"{self!r} is neither true nor false: compare it with {type(self).__name__}.zero()")

    def _display(self) -> tuple[str, str]:
        if self._base == 0:
            return "0", next(unit for unit, factor in self.units.items() if factor == 1)
        # Never hide a digit of the original measurement to save space.
        choices = []
        for unit, factor in self.units.items():
            if isinstance(self, Length) and unit in {"in", "ft"}:
                continue
            count = self.count(unit)
            if factor == 1 or count * factor == self._base:
                amount = _digits(count)
                choices.append((len(amount) + len(unit), -factor, amount, unit))
        _, _, amount, unit = min(choices)
        return amount, unit

    def __str__(self) -> str:
        return " ".join(self._display())

    def __repr__(self) -> str:
        count, unit = self._display()
        base = next(name for name, factor in self.units.items() if factor == 1)
        if not self._base.is_integer():
            count, unit = _digits(self._base), base
        if type(self) in _BUILTINS:
            return f"{unit.replace('/', '_per_')}({count})"
        if not self._base.is_integer():
            return f"{type(self).__name__}(1, {base!r}) * {count}"
        return f"{type(self).__name__}({count}, {unit!r})"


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
        # Preserve the written number for survey examples.
        if self.count(unit) != count:
            self._given = (count, unit)

    # Mypy forbids widening an inherited operator, even when its scalar
    # overload is unchanged. Keep the extra products on Length alone.
    @overload
    def _multiply(self, times: float) -> Self: ...
    @overload
    def _multiply(self, times: Length) -> AreaSize: ...

    def _multiply(self, times: float | Length) -> Self | AreaSize:
        if isinstance(times, Length):
            return AreaSize.of_base((self._base * times._base) / 1e10)
        return super().__mul__(times)

    __mul__ = _multiply


class Height(_Ordered):
    """A surveyed level. Subtract another height to get a signed length."""

    __slots__ = ()

    def __init__(self, level: Length) -> None:
        if type(level) is not Length:
            raise TypeError(_HEIGHT_ADVICE)
        self._base = level._base

    def above_datum(self) -> Length:
        """Return the signed length measured from the map's datum."""
        return Length.of_base(self._base)

    def __add__(self, offset: Length) -> Height:
        if type(offset) is not Length:
            raise TypeError(_HEIGHT_ADVICE)
        return Height(self.above_datum() + offset)

    __radd__ = __add__

    @overload
    def __sub__(self, other: Height) -> Length: ...
    @overload
    def __sub__(self, other: Length) -> Height: ...

    def __sub__(self, other: Height | Length) -> Length | Height:
        if isinstance(other, Height):
            return self.above_datum() - other.above_datum()
        return Height(self.above_datum() - other)

    def _refuse(self, *others: Never) -> Never:
        raise TypeError(_HEIGHT_ADVICE)

    __mul__ = __rmul__ = __truediv__ = __rtruediv__ = _refuse

    def __bool__(self) -> bool:
        raise TypeError(_HEIGHT_ADVICE)

    def __repr__(self) -> str:
        return f"Height({self.above_datum()!r})"


class Duration(Quantity):
    """Elapsed time in milliseconds."""

    units = {"ms": 1, "s": 1000}

    @override
    def __rtruediv__(self, number: Length) -> Speed:
        if not isinstance(number, Length):
            raise self._inverse()
        return Speed.of_base(number._base / self._base)


class AreaSize(Quantity):
    """Plan area in square decimetres. A drawing is an Area."""

    units = {"dm2": 1, "m2": 100}


class Speed(Quantity):
    """Distance per time, in millimetres per second."""

    units = {"mm/s": 1, "m/s": 1000}


class Slope(Quantity):
    """Signed fall per horizontal distance in millimetres per metre."""

    units = {"mm/m": 1, "pct": 10}

    def over(self, run: Length) -> Length:
        """Return the signed fall over a horizontal length, without snapping it."""
        if type(run) is not Length:
            raise TypeError("over takes a Length")
        return Length.of_base((self._base * run._base) / 1000.0)

    def show(self: Slope, unit: Unit[Slope]) -> str:
        """Format a reading for display after judging."""
        count = self.count(unit)
        label = "%" if unit.symbol == "pct" else "mm per m"
        return f"{_digits(count)} {label}"

    @override
    def __str__(self) -> str:
        return self.show(mm_per_m)


class Angle(Quantity):
    """An angle in millidegrees. Clockwise turns are positive."""

    units = {"mdeg": 1, "deg": 1000}


class Bearing(_Reading):
    """A clockwise direction from north. Add a turn or measure one with turn_to."""

    __slots__ = ()

    def __init__(self, direction: float | Angle) -> None:
        value, scale = (direction._base, 1_000_000) if isinstance(direction, Angle) else (direction, 1_000_000_000)
        _checked(value * scale)
        # Wrap before scaling so that a change of turn does not create a tie.
        wrapped = value % (360_000_000_000 // scale)
        self._base = round(wrapped * scale) % 360_000_000_000

    @overload
    def count(self, unit: str) -> float: ...
    @overload
    def count(self, unit: Unit[Angle]) -> float: ...
    def count(self, unit: str | Unit[Angle] | None = None) -> float:
        """Return the direction in degrees or millidegrees."""
        if unit is None:
            raise TypeError("Give count a unit, as in direction.count(deg).")
        symbol = Angle.zero()._symbol(unit)
        return self._base / (1_000_000 * Angle.factor(symbol))

    def __add__(self, turn: Angle) -> Bearing:
        if type(turn) is not Angle:
            raise TypeError("Add an Angle to a Bearing. Use a.turn_to(b) to measure a turn.")
        result = Bearing(turn)
        result._base = (self._base + result._base) % 360_000_000_000
        return result

    def _refuse(self, *others: Never) -> Never:
        raise TypeError("Use a.turn_to(b) for the signed turn between bearings.")

    __neg__ = __lt__ = __le__ = __gt__ = __ge__ = __sub__ = __mul__ = __rmul__ = _refuse

    def __repr__(self) -> str:
        return f"bearing({_digits(self.count(deg))})"

    def __str__(self) -> str:
        return f"{_digits(self.count(deg))} deg"

    def turn_to(self, after: Bearing) -> Angle:
        """Return the shortest turn to another direction in (−180, 180] degrees."""
        self._need(after, "turn between")
        change = after._base - self._base
        if change > 180_000_000_000:
            change -= 360_000_000_000
        if change <= -180_000_000_000:
            change += 360_000_000_000
        return Angle.of_base(change / 1_000_000)


def bearing(direction: float | Angle) -> Bearing:
    """Wrap a clockwise direction in degrees or an Angle into [0°, 360°)."""
    return Bearing(direction)


def slope(fall: Length, run: Length) -> Slope:
    """Return the signed slope. A zero run gives an arithmetic gap in a rule."""
    if type(fall) is not Length or type(run) is not Length:
        raise TypeError("slope takes two lengths")
    return Slope.of_base((fall._base * 1000.0) / run._base)


#: The kinds that 0.1.1 did not have.
_LATER = (Duration, AreaSize, Speed, Slope, Angle)
_BUILTINS = (Length, *_LATER)

um = Unit(Length, "um")
mm = Unit(Length, "mm", _first=True)
cm = Unit(Length, "cm")
m = Unit(Length, "m")
meters = Unit(Length, "m", _first=True)
km = Unit(Length, "km")
ms = Unit(Duration, "ms")
s = Unit(Duration, "s")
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
