"""A value all along one line or a chain. Distances follow the first side."""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from typing import NoReturn

from loxodrome.rules import core
from loxodrome.rules.measure import Place
from loxodrome.rules.measurement import Unknown
from loxodrome.rules.quantities import Length
from loxodrome.rules.schema import Line

_Side = Line | Sequence[Line]


def nearest_gap(left: _Side, right: _Side, /) -> Profile:
    """Distance from each place on the left to the closest place anywhere on the right.

    Give lines in order, in either direction. A section cuts only the left.
    Raises NoVerdict on an empty, disconnected or upright side.
    """
    return Profile(_known(core.along_open(3, _side(left), _side(right))))


def paired_gap(left: _Side, right: _Side, /) -> Profile:
    """Plan distance between places the same fraction of the way along each side.

    Give pieces in order, in either direction. The second side turns to
    match ends. Raises NoVerdict on an empty, disconnected or upright side.
    """
    return Profile(_known(core.along_open(0, _side(left), _side(right))))


def height_above(left: _Side, right: _Side, /) -> Profile:
    """Trace the left height minus the right at paired fractions of length.

    Give a line or connected sequence on each side. Pair as for
    `paired_gap`. A required missing height gives NoVerdict.
    """
    return Profile(_known(core.along_open(1, _side(left), _side(right))))


def heights(line: _Side, /) -> Profile:
    """Trace signed height along one surveyed line or a connected sequence.

    The rate of change is signed slope. Missing samples needed for an
    answer or a missing stretch give NoVerdict.
    """
    return Profile(_known(core.along_open(2, _side(line), -1)))


class Profile:
    """A length measured along a line or chain, valid for one judgement.

    Use `nearest_gap`, `paired_gap`, `heights` or `height_above` to obtain it.
    Offsets follow the first side. A missing stretch or required height
    raises NoVerdict. Offsets and limits must be finite Length values or
    the method raises TypeError. A stale handle can raise ValueError.
    """

    def __init__(self, number: int) -> None:
        self._n = number

    def min(self) -> Reading:
        """The first least value, including between drawn positions."""
        return Reading(_known(core.along_read(self._n, 0, 0)))

    def max(self) -> Reading:
        """The first greatest value."""
        return Reading(_known(core.along_read(self._n, 1, 0)))

    def at(self, after: Length, /) -> Reading:
        """Read at an offset from this stretch's start. Outside it, raise NoVerdict."""
        return Reading(_known(core.along_read(self._n, 2, _um(after))))

    def mean(self) -> Length:
        """The mean weighted by length."""
        return Length.of_base(_stat(self._n, 0))

    def max_rate(self) -> float:
        """Greatest absolute change per unit of length, including both sides of bends."""
        return _stat(self._n, 1)

    def share_below(self, limit: Length, /) -> float:
        """Fraction of the length strictly below a limit such as mm(850), from 0 to 1."""
        return _stat(self._n, 2, _um(limit))

    def rate_at(self, after: Length, /) -> float:
        """Signed change per length, looking ahead except at the end."""
        return _stat(self._n, 3, _um(after))

    def length(self) -> Length:
        """Length of this stretch on the first side."""
        return Length.of_base(_stat(self._n, 4))

    def change_over(self, over: Length, /) -> Profile:
        """End height minus start height over every window of this length.

        Use heights or height_above. A change can itself be changed.
        A fall is negative. The reading points at the start and beside
        points at the end on the same line. A short stretch gives NoVerdict.
        Give a positive finite length such as m(5).
        """
        hint = "use a height profile and a positive finite window length, as in heights(line).change_over(m(5))"
        if type(over) is not Length:
            raise TypeError(hint)
        window = over._base
        if not math.isfinite(window) or window <= 0:
            raise ValueError(hint)
        changed = core.along_change(self._n, window)
        if changed < 0:
            _missing(hint)
        return Profile(changed)

    def first(self, length: Length, /) -> Profile:
        """Require the full length or raise NoVerdict. Use up_to to accept less."""
        return Profile(_known(core.along_slice(self._n, 0, _um(length), 0)))

    def up_to(self, length: Length, /) -> Profile:
        """Take this much from the start or the whole stretch if shorter."""
        return Profile(_known(core.along_slice(self._n, 3, _um(length), 0)))

    def trim(self, length: Length, /) -> Profile:
        """Remove this length from each end. An empty remainder raises NoVerdict."""
        return Profile(_known(core.along_slice(self._n, 1, _um(length), 0)))

    def between(self, start: Length, end: Length, /) -> Profile:
        """Keep the stretch from start to end, both measured from its current start.

        An unavailable or empty stretch raises NoVerdict.
        """
        return Profile(_known(core.along_slice(self._n, 2, _um(start), _um(end))))

    def swings(self, at_least: Length) -> list[ProfileSwing]:
        """Rises and falls of at least this size, ignoring smaller reversals.

        Give a positive finite length for ``at_least``.
        The readings include every turning point, but a change that matches
        the limit to the last digit can fall on either side because of
        ordinary floating-point rounding far below a micrometer.
        Only equal readings tie.
        A swing leaves the last tied start and reaches the first tied end.
        """
        limit = _um(at_least)
        if limit <= 0:
            raise ValueError("at_least must be positive")
        result: list[ProfileSwing] = []
        direction = 0
        readings = self._walk()
        first = next(readings)
        low = high = first.value._base
        low_first = low_last = high_first = high_last = first
        for here in readings:
            value = here.value._base
            if direction <= 0 and value - low >= limit:
                if direction < 0:
                    result.append(ProfileSwing(high_last, low_first))
                direction = 1
                high_first = high_last = here
                high = value
            elif direction >= 0 and high - value >= limit:
                if direction > 0:
                    result.append(ProfileSwing(low_last, high_first))
                direction = -1
                low_first = low_last = here
                low = value
            else:
                if direction <= 0 and value <= low:
                    if value < low:
                        low_first, low = here, value
                    low_last = here
                if direction >= 0 and value >= high:
                    if value > high:
                        high_first, high = here, value
                    high_last = here
        if direction > 0:
            result.append(ProfileSwing(low_last, high_first))
        elif direction < 0:
            result.append(ProfileSwing(high_last, low_first))
        return result

    def readings(self) -> list[Reading]:
        """The ends, breaks (including nearest switches) and interior minima, in order."""
        return list(self._walk())

    def _walk(self) -> Iterator[Reading]:
        numbers = _known(core.along_walk(self._n))
        return (Reading(int(core.list_at(numbers, i))) for i in range(core.list_count(numbers)))


class Reading:
    """One value and where it holds, for this judgement only."""

    def __init__(self, number: int) -> None:
        self._n = number

    @property
    def value(self) -> Length:
        """The measured length."""
        return Length.of_base(core.reading_length(self._n, 0))

    @property
    def after(self) -> Length:
        """Distance from the original start, also on a shorter stretch."""
        return Length.of_base(core.reading_length(self._n, 1))

    @property
    def at(self) -> Place:
        """The place on the first side."""
        return Place(_known(core.reading_place(self._n, 0)))

    @property
    def beside(self) -> Place:
        """Window end for a change, same place for heights, otherwise the match on the second side."""
        return Place(_known(core.reading_place(self._n, 1)))


class ProfileSwing:
    """One change and its length along the first side."""

    def __init__(self, start: Reading, end: Reading) -> None:
        self._start = start
        self._end = end

    @property
    def start(self) -> Reading:
        """Last visit to the starting extreme."""
        return self._start

    @property
    def end(self) -> Reading:
        """First visit to the ending extreme."""
        return self._end

    @property
    def change(self) -> Length:
        """Signed difference between the end and start values."""
        return self.end.value - self.start.value

    @property
    def length(self) -> Length:
        """Distance along the first side between the two readings."""
        return self.end.after - self.start.after


def _side(lines: _Side) -> int:
    made = core.list_new()
    for line in (lines,) if isinstance(lines, Line) else lines:
        if not isinstance(line, Line):
            raise TypeError("a side takes a line or a sequence of lines")
        core.list_add(made, line._n)
    return made


def _um(length: Length) -> float:
    if type(length) is not Length or not math.isfinite(length._base):
        raise TypeError("a profile takes a finite length, such as mm(850) or m(2)")
    return length._base


def _stat(profile: int, how: int, amount: float = 0) -> float:
    result = core.along_stat(profile, how, amount)
    if not math.isfinite(result):
        _missing()
    return result


def _known(number: int) -> int:
    if number < 0:
        _missing()
    return number


def _missing(message: str = "the profile is too large or from another judgement") -> NoReturn:
    why = core.why()
    if why < 0:
        raise ValueError(message)
    raise Unknown("profile", why)
