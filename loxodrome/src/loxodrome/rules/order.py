"""List operations on map things during one judgement."""

from collections.abc import Callable, Sequence
from functools import cmp_to_key
from typing import TypeVar

from loxodrome.rules.quantities import Quantity
from loxodrome.rules.schema import Thing, _judged

_T = TypeVar("_T", bound=Thing)


def in_order(things: Sequence[_T], key: Callable[[_T], float | Quantity] | None = None) -> list[_T]:
    """Copy in ascending id order, keeping repeats. An optional numeric reading comes before id.

    Read each key once in input order. An unavailable key propagates its gap.
    """

    def reading(thing: _T) -> float:
        value = key(thing) if key else 0
        return value._base if isinstance(value, Quantity) else value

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
