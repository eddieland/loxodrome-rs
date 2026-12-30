"""Stand-ins for the words of a rule, for the type checker and for plain Python. Only the comparisons do real work."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, Literal, NoReturn, TypeVar, overload

from loxodrome.rules import Ground, Length, Place, Quantity, Thing

_T = TypeVar("_T", bound=Quantity | int)
_Q = TypeVar("_Q", bound=Quantity)


class Comparison:
    """A reading beside a limit, for the engine to judge."""

    def __init__(self, reading: Quantity | int, sign: str, limit: Declared[Any]) -> None:
        self.text = f"{reading!r} {sign} {limit!r}"

    def __bool__(self) -> NoReturn:
        raise TypeError(f"{self.text} is no yes or no: the engine decides. Return check(…)")


class Declared(Generic[_T]):
    """What `limit(…)` gives. In the engine it also has its name, range and reason."""

    def __init__(self, value: Any = None) -> None:
        self.value = value

    def __repr__(self) -> str:
        return f"limit({self.value!r})"


# Python asks the limit for `>=` once the reading gives up on `<=`. Each kind has only its own sign.
class AtMost(Declared[_T]):
    """The reading may equal it. Written `reading <= limit`."""

    def __ge__(self, reading: _T) -> Comparison:
        return Comparison(reading, "<=", self)


class AtLeast(Declared[_T]):
    """The reading may equal it. Written `reading >= limit`."""

    def __le__(self, reading: _T) -> Comparison:
        return Comparison(reading, ">=", self)


class Below(Declared[_T]):
    """Equality fails. Written `reading < limit`."""

    def __gt__(self, reading: _T) -> Comparison:
        return Comparison(reading, "<", self)


class Above(Declared[_T]):
    """Equality fails. Written `reading > limit`."""

    def __lt__(self, reading: _T) -> Comparison:
        return Comparison(reading, ">", self)


class Fits(AtMost[_T], AtLeast[_T], Below[_T], Above[_T]):
    """Lets one `limit(…)` be the default of any kind. The annotation picks the kind."""


@overload
def limit(value: int, *, range: tuple[int, int] | None = None, why: str) -> Fits[int]: ...
@overload
def limit(value: _Q, *, exact: Literal[True], range: tuple[_Q, _Q] | None = None, why: str) -> Fits[_Q]: ...
@overload
def limit(value: _Q, *, round_to: _Q, range: tuple[_Q, _Q] | None = None, why: str) -> Fits[_Q]: ...
@overload
def limit(*, exact: Literal[True]) -> Fits[Any]: ...
@overload
def limit(*, round_to: Quantity) -> Fits[Any]: ...
@overload
def limit() -> Fits[int]: ...
def limit(value: Any = None, **how: Any) -> Fits[Any]:
    """Declare a limit as the default of its parameter. Without a number, a .toml file beside the rule has it."""
    return Fits(value)


def setting(value: _T, *, range: tuple[_T, _T] | None = None, why: str) -> _T:
    """Declare a number that the rule reads and does not judge by."""
    return value


def at_most(reading: _T, limit: AtMost[_T]) -> Comparison:
    """The word for `<=`."""
    return Comparison(reading, "<=", limit)


def at_least(reading: _T, limit: AtLeast[_T]) -> Comparison:
    """The word for `>=`."""
    return Comparison(reading, ">=", limit)


def below(reading: _T, limit: Below[_T]) -> Comparison:
    """The word for `<`."""
    return Comparison(reading, "<", limit)


def above(reading: _T, limit: Above[_T]) -> Comparison:
    """The word for `>`."""
    return Comparison(reading, ">", limit)


class Checked:
    """What `check(…)` gives."""


class Pass:
    """Yes, for a rule without a number."""


class Fail:
    """No, with the reason that the reader gets."""

    def __init__(self, why: str, *, at: Ground | Thing | None = None, **places: Ground | Thing) -> None: ...


class Skip:
    """This rule does not concern this thing."""

    def __init__(self, why: str) -> None: ...


class Gap:
    """The map does not say enough."""

    def __init__(self, reason: str, about: Thing) -> None: ...


class Done:
    """The answers were sent with `emit(…)`."""


Outcome = Checked | Pass | Fail
Result = Outcome | Skip | Gap | Done
_Rule = TypeVar("_Rule", bound=Callable[..., Result])


class When:
    """An exception, as in the settings of today."""

    def __init__(
        self,
        where: dict[str, Any] | None = None,
        *,
        any_of: list[dict[str, Any]] | None = None,
        limits: dict[str, Quantity | int] | None = None,
    ) -> None: ...


def rule(id: str, *, version: int, **options: object) -> Callable[[_Rule], _Rule]:
    """Declare a rule. It has no `limit=` and no `numbers=` any more."""
    return lambda judge: judge


def check(
    first: Comparison,
    *others: Comparison,
    at: Ground | Thing | None = None,
    could_grow: Gap | None = None,
    **places: Ground | Thing,
) -> Checked:
    """Hand the comparisons to the engine. Any other keyword names a place to show."""
    return Checked()


def emit(other: Thing, answer: Outcome | Callable[[], Outcome], along: Ground | None = None) -> None:
    """Send an answer about another thing."""


def distance(a: Ground | Thing, b: Ground | Thing) -> Length:
    """Measure the plan distance. A thing drawn as a point stands for its place."""
    raise NotImplementedError


def height_at(line: Thing, place: Place) -> Length:
    """Interpolate the height of a line at a place."""
    raise NotImplementedError


def knows_height(line: Thing, place: Place) -> bool:
    """Does the survey have a height there?"""
    raise NotImplementedError
