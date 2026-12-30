"""Study only. Use the park's rounding routine and length factors outside the rule compiler."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Generic, TypeVar, overload

from loxodrome.rules import Length as OriginalLength
from loxodrome.rules.quantities import whole
from typing_extensions import Self

Q = TypeVar("Q", bound="Measure")


@dataclass(frozen=True)
class Unit(Generic[Q]):
    """A generated constructor that also names a conversion."""

    kind: type[Q]
    symbol: str

    def __call__(self, n: float) -> Q:
        """Construct in this unit."""
        return self.kind(n, self.symbol)

    def __rmul__(self, n: float) -> Q:
        return self(n)


class Measure:
    """Same-kind operations on unrounded readings."""

    units: ClassVar[dict[str, float]]

    def __init__(self, n: float, symbol: str) -> None:
        self._base = float(whole(n * self.units[symbol]))

    @classmethod
    def of_base(cls, n: float) -> Self:
        """Preserve fractions during arithmetic."""
        value = cls.__new__(cls)
        value._base = n
        return value

    def _same(self, other: Self) -> float:
        if type(self) is not type(other):
            raise TypeError(f"expected {type(self).__name__}, got {type(other).__name__}")
        return other._base

    def __add__(self, other: Self) -> Self:
        return self.of_base(self._base + self._same(other))

    def __sub__(self, other: Self) -> Self:
        return self.of_base(self._base - self._same(other))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Measure) and type(self) is type(other) and self._base == other._base

    def __lt__(self, other: Self) -> bool:
        return self._base < self._same(other)

    def __le__(self, other: Self) -> bool:
        return self._base <= self._same(other)

    def __abs__(self) -> Self:
        return self.of_base(abs(self._base))

    @classmethod
    def zero(cls) -> Self:
        """Supply the kind even when there are no values."""
        return cls.of_base(0.0)

    def count(self, unit: str | Unit[Self]) -> float:
        """Keep the old string argument too."""
        if isinstance(unit, str):
            return self._base / self.units[unit]
        if type(self) is not unit.kind:
            raise TypeError(f"{unit.symbol} measures {unit.kind.__name__}, not {type(self).__name__}")
        return self._base / self.units[unit.symbol]

    def nearest(self, step: Self) -> Self:
        """Snap locally to a positive step, halves away from zero."""
        if step <= self.zero():
            raise ValueError("the step must be positive")
        return self.of_base(whole(self._base / step._base) * step._base)

    def nonnegative(self) -> Self:
        """Clip negative readings at zero."""
        return max(self, self.zero())

    def between(self, low: Self, high: Self) -> bool:
        """Include both ends."""
        if low > high:
            raise ValueError("the lower end exceeds the upper end")
        return low <= self <= high

    def clamp(self, low: Self, high: Self) -> Self:
        """Clip to the closed interval."""
        if self.between(low, high):
            return self
        return low if self < low else high


class Weight(Measure):
    """As in the park schema."""

    units = {"g": 1, "kg": 1000}


class Slope(Measure):
    """Signed fall per plan distance."""

    units = {"mm/m": 1, "pct": 10}

    def show(self, unit: Unit[Self]) -> str:
        """Host label only. Retain the actual numeric reading separately."""
        label = {"pct": "%", "mm/m": "mm per m"}[unit.symbol]
        return f"{self.count(unit):g} {label}"


class AreaSize(Measure):
    """Area of a shape in square decimetres."""

    units = {"dm2": 1, "m2": 100}


class Duration(Measure):
    """Time interval."""

    units = {"ms": 1, "s": 1000}


class Speed(Measure):
    """Distance per time."""

    units = {"mm/s": 1, "m/s": 1000}


class Length(Measure):
    """Stand-in for a generated length with just two product rules."""

    units = OriginalLength.units

    @overload
    def __mul__(self, other: float) -> Self: ...
    @overload
    def __mul__(self, other: Length) -> AreaSize: ...

    def __mul__(self, other: float | Length) -> Self | AreaSize:
        if isinstance(other, Length):
            return AreaSize.of_base((self._base * other._base) / 1e10)
        return self.of_base(self._base * other)

    @overload
    def __truediv__(self, other: float) -> Self: ...
    @overload
    def __truediv__(self, other: Length) -> float: ...
    @overload
    def __truediv__(self, other: Duration) -> Speed: ...

    def __truediv__(self, other: float | Length | Duration) -> Self | float | Speed:
        if isinstance(other, Length):
            return self._base / other._base
        if isinstance(other, Duration):
            return Speed.of_base(self._base / other._base)
        return self.of_base(self._base / other)


mm, m = Unit(Length, "mm"), Unit(Length, "m")
g, kg = Unit(Weight, "g"), Unit(Weight, "kg")
mm_per_m, pct = Unit(Slope, "mm/m"), Unit(Slope, "pct")
seconds = Unit(Duration, "s")
m_per_s = Unit(Speed, "m/s")
dm2 = Unit(AreaSize, "dm2")


def slope(fall: Length, run: Length) -> Slope:
    """Scale before dividing. Python's rule boundary handles division by zero."""
    return Slope.of_base((fall.count("um") * 1000) / run.count("um"))


@dataclass(frozen=True)
class AtMost(Generic[Q]):
    """A typed parameter, not a numeric threshold in the guest."""

    key: str


@dataclass(frozen=True)
class Reading(Generic[Q]):
    """Only test the pairing. The engine compares it."""

    value: Q

    def at_most(self, limit: AtMost[Q]) -> tuple[Q, AtMost[Q]]:
        """Retain the full reading."""
        return self.value, limit


def reading(value: Q) -> Reading[Q]:
    """Infer the kind before the limit enters the expression."""
    return Reading(value)
