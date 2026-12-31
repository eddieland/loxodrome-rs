"""List operations on map things during one judgement."""

from collections.abc import Callable, Sequence
from functools import cmp_to_key
from math import isfinite
from typing import TypeVar

from loxodrome.rules.errors import NoVerdict
from loxodrome.rules.quantities import Quantity, _NonfiniteQuantity
from loxodrome.rules.schema import Thing, _judged

_T = TypeVar("_T", bound=Thing)


def in_order(things: Sequence[_T], key: Callable[[_T], float | Quantity] | None = None) -> list[_T]:
    """Copy in ascending id order, keeping repeats. An optional numeric reading comes before id.

    Read each key once in input order. An unavailable key propagates its gap.
    A non-finite key gives an arithmetic gap on that thing.
    """

    def reading(thing: _T) -> float:
        if key is None:
            return 0
        try:
            value = key(thing)
        except _NonfiniteQuantity as wrong:
            raise NoVerdict("arithmetic", thing) from wrong
        number = value._base if isinstance(value, Quantity) else value
        if isinstance(number, float) and not isfinite(number):
            raise NoVerdict("arithmetic", thing)
        return number

    def compare(left: tuple[float, _T], right: tuple[float, _T]) -> int:
        x, a = left
        y, b = right
        if x != y:
            return -1 if x < y else 1
        if a == b:
            return 0
        # Only an explicit pair guard should record a skipped owner.
        if a._n == _judged.get():
            return 1 if b.precedes(a) else -1
        return -1 if a.precedes(b) else 1

    return [one for _, one in sorted(((reading(t), t) for t in things), key=cmp_to_key(compare))]


def reachable(start: _T, neighbours: Callable[[_T], Sequence[_T]], steps: int | None = None) -> list[_T]:
    """Visit connected things once in breadth first order, breaking ties by id. Excludes the start.

    Read neighbours once per visited thing, starting at start. Propagate gaps.
    If a new thing lies beyond steps, raise cannot_measure at the frontier.
    """
    if steps is not None and steps < 0:
        raise NoVerdict("cannot_measure", start)
    result: list[_T] = []
    seen = {start}
    layer = [start]
    while layer:
        following = []
        for here in layer:
            for other in neighbours(here):
                if other in seen:
                    continue
                if steps == 0:
                    raise NoVerdict("cannot_measure", here)
                seen.add(other)
                following.append(other)
        layer = in_order(following) if len(following) > 1 else following
        result.extend(layer)
        if steps is not None:
            steps -= 1
    return result
