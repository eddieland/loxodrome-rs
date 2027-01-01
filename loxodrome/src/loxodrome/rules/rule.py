"""What a rule says about itself, and how its examples are drawn."""

from __future__ import annotations

import ast
import inspect
import json
import types
import typing
from collections.abc import Callable, Iterable
from contextvars import ContextVar
from dataclasses import dataclass
from math import isfinite, log, sqrt
from pathlib import Path
from typing import Any, Concatenate, Generic, Literal, Never, NoReturn, ParamSpec, Protocol

from typing_extensions import TypeVar

from loxodrome.rules import core
from loxodrome.rules.drawing import GeoLineMaybeZ, GeoLineZ, Geometry
from loxodrome.rules.errors import NoVerdict, SchemaError, _divided_by_zero
from loxodrome.rules.measure import Ground
from loxodrome.rules.measurement import Unknown, editions
from loxodrome.rules.quantities import _HEIGHT_ADVICE, AreaSize, Height, Length, Quantity, Slope, _Threshold
from loxodrome.rules.schema import Area, Line, Point, Property, Schema, Thing
from loxodrome.rules.settings import Settings, Severity, Timing, When, snapshot

#: What a rule can measure.
Value = Quantity | int


#: A function that measures a thing, or both ends of a link.
Judge = Callable[..., "Measured"]
_Judge = TypeVar("_Judge", bound=Judge)


class Limit(_Threshold):
    """The limit that a measured value is compared with: its name, which ends in its unit, and what it is.

    Set value, range and why here or keep settings in the file beside the rule.
    Set `exact=True` to compare the full reading or `exact=False` to round to the named unit.
    If omitted, the settings file can choose per limit. The default is rounding.
    """

    #: 1 if a smaller limit is stricter, -1 if a larger one is.
    stricter = 1
    upper: str | None = None
    break_at = False
    _height = False
    _round_to: dict[str, str | int] | None = None
    __settings: dict[str, object] | None = None

    def __init__(
        self,
        name: str,
        of: type[Quantity] | None = None,
        *,
        exact: bool | None = None,
        value: float | Length | None = None,
        range: tuple[float | Length, float | Length] | None = None,
        why: str | None = None,
    ) -> None:
        Limit._record(self, value=value, range=range, why=why)
        if exact is not None and (type(exact) is not bool or not self.stricter):
            raise SchemaError(f"{name}: use exact=True or exact=False on a limit")
        self.exact = exact
        if of is not None and not (isinstance(of, type) and issubclass(of, Quantity)):
            raise SchemaError(
                f"{name} is {of!r}: write what it is, such as `Length`. Give the number with value= or in TOML"
            )
        self.name = name
        #: Nothing for a whole number.
        self.of = of

    def _record(self, **values: object) -> None:
        # A custom subclass can have its own value= without supplying a default.
        for key, value in values.items():
            if value is not None:
                if self.__settings is None:
                    self.__settings = {}
                self.__settings[key] = value

    def _defaults(self) -> dict[str, object]:
        return self.__settings or {}


_T = TypeVar("_T", bound=Value | Height, default=Any)


@dataclass(frozen=True)
class Comparison:
    """One reading paired with its limit, as in `count <= max_posts`.

    Give the comparison directly to `check`. Using it as a condition in
    `if`, `and` or `or` raises TypeError.
    """

    reading: Value | Height
    limit: Limit

    def __bool__(self) -> NoReturn:
        raise TypeError(
            f"a comparison with {self.limit.name} is no yes or no. Return check(…) and let the engine decide"
        )


# A strict limit is still a legacy AtMost or AtLeast. Its inherited
# inclusive comparison accepts no reading unless this is a limit() default.
_Reading = TypeVar("_Reading", bound=Value | Height, contravariant=True, default=Any)
_Inclusive = TypeVar("_Inclusive", bound=Value | Height, contravariant=True, default=Never)


class AtMost(Limit, Generic[_Reading]):
    """Allow the named maximum and everything below it.

    For a count use `AtMost("max_apples", value=3, why="Protect young branches.")`.
    Give `Length` as the second argument for millimetres. Passing a number
    instead of a quantity type raises SchemaError.
    """

    def __ge__(self, reading: _Reading) -> Comparison:
        return Comparison(reading, self)


class AtLeast(Limit, Generic[_Reading]):
    """Allow the named minimum and everything above it.

    Omit `of` for a whole count. By default, `AtLeast("min_room_mm", Length)`
    rounds to millimetres before comparison. Add `exact=True` to compare
    the full reading.
    """

    stricter = -1

    def __le__(self, reading: _Reading) -> Comparison:
        return Comparison(reading, self)


class Below(AtMost[_Inclusive], Generic[_Reading, _Inclusive]):
    """Require less than the named setting. Equality fails.

    Omit `of` for counts or supply the quantity type named by the unit suffix.
    """

    break_at = True

    def __gt__(self, reading: _Reading) -> Comparison:
        return Comparison(reading, self)


class Above(AtLeast[_Inclusive], Generic[_Reading, _Inclusive]):
    """Require more than the named setting. Equality fails.

    Omit `of` for counts or supply the quantity type named by the unit suffix.
    """

    break_at = True

    def __lt__(self, reading: _Reading) -> Comparison:
        return Comparison(reading, self)


class Band(Limit):
    """Fail strictly between the lower and upper settings. Both ends pass.

    Give the lower name first. Both settings need the same unit, as in
    `Band("level_mm", "room_mm", Length)`. The comparison applies to
    both ends. Omit `of` for whole counts.
    """

    def __init__(
        self,
        name: str,
        upper: str,
        of: type[Quantity] | None = None,
        *,
        exact: bool | None = None,
        value: float | Length | None = None,
        range: tuple[float | Length, float | Length] | None = None,
        why: str | None = None,
        upper_value: float | Length | None = None,
        upper_range: tuple[float | Length, float | Length] | None = None,
        upper_why: str | None = None,
    ) -> None:
        super().__init__(name, of, exact=exact, value=value, range=range, why=why)
        Limit._record(self, upper_value=upper_value, upper_range=upper_range, upper_why=upper_why)
        self.upper = upper


class Input(Limit):
    """Declare an input in a rule's `numbers`.

    Read it with `setting` and the same quantity type, or omit the type
    for counts. A change to this setting requires a fresh measurement.
    """

    stricter = 0


_numbers: ContextVar[tuple[Limit, ...]] = ContextVar("numbers", default=())
_Q = TypeVar("_Q", bound=Quantity)
_Setting = TypeVar("_Setting", bound=Value)


class _Fits(Above[_T | _Inclusive, _T | _Inclusive], Below[_T | _Inclusive, _T | _Inclusive]):
    """A length default also fits a Height limit. The annotation chooses the reading."""


@typing.overload
def limit(value: int, *, range: tuple[int, int] | None = None, why: str) -> _Fits[int]: ...
@typing.overload
def limit(
    value: Length, *, exact: Literal[True], range: tuple[Length, Length] | None = None, why: str
) -> _Fits[Length, Height]: ...
@typing.overload
def limit(
    value: Length, *, round_to: Length, range: tuple[Length, Length] | None = None, why: str
) -> _Fits[Length, Height]: ...
@typing.overload
def limit(value: _Q, *, exact: Literal[True], range: tuple[_Q, _Q] | None = None, why: str) -> _Fits[_Q]: ...
@typing.overload
def limit(value: _Q, *, round_to: _Q, range: tuple[_Q, _Q] | None = None, why: str) -> _Fits[_Q]: ...
@typing.overload
def limit(*, exact: Literal[True]) -> _Fits[Any]: ...
@typing.overload
def limit(*, round_to: Length) -> _Fits[Length, Height]: ...
@typing.overload
def limit(*, round_to: _Q) -> _Fits[_Q]: ...
@typing.overload
def limit() -> _Fits[int]: ...
def limit(value: Value | None = None, **options: object) -> _Fits[Any]:
    """Give a limit its default value in the rule signature.

    The parameter type chooses the comparison. For a count, write
    `max_posts: AtMost[int] = limit(3, why="Room for three posts")`.
    For a quantity, give the value its unit and choose `exact=True` to
    compare the full reading or `round_to=mm(5)` to round to the nearest
    five millimetres. A step can be fractional, as in `round_to=mm(0.5)`.
    Half steps round away from zero.

    Write literal values. Use `range` to bound the values a profile can
    choose. If the numbers live in TOML, leave out the value, range and
    reason here, keeping the comparison choice for a quantity.
    """
    return _Fits(f"limit({value!r})")


def at_most(reading: _T, limit: AtMost[_T]) -> Comparison:
    """Use `at_most(reading, limit)` in `check` for `reading <= limit`. Equality passes."""
    return limit >= reading  # pyrefly: ignore[unsupported-operation]


def at_least(reading: _T, limit: AtLeast[_T]) -> Comparison:
    """Use `at_least(reading, limit)` in `check` for `reading >= limit`. Equality passes."""
    return limit <= reading  # pyrefly: ignore[unsupported-operation]


def below(reading: _T, limit: Below[_T]) -> Comparison:
    """Use `below(reading, limit)` in `check` for `reading < limit`. Equality fails."""
    return limit > reading  # pyrefly: ignore[unsupported-operation]


def above(reading: _T, limit: Above[_T]) -> Comparison:
    """Use `above(reading, limit)` in `check` for `reading > limit`. Equality fails."""
    return limit < reading  # pyrefly: ignore[unsupported-operation]


def _one_edit(a: str, b: str) -> bool:
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    for i, char in enumerate(a):
        if char != b[i]:
            if len(a) != len(b):
                return a[i:] == b[i + 1 :]
            return a[i + 1 :] == b[i + 1 :] or a[i:] == b[i : i + 2][::-1] + b[i + 2 :]
    return len(a) != len(b)


def _slot(name: str, of: type[Quantity] | None, reading: bool, *, value: object = None) -> int:
    for at, number in enumerate(_numbers.get()):
        if number.name == name:
            if number.of != of or isinstance(number, Input) == reading:
                word = "setting" if isinstance(number, Input) else "also"
                raise SchemaError(f"{name} needs {word} with {(number.of or int).__name__}")
            return at
    if (
        reading
        and isinstance(name, str)
        and 4 <= len(name) <= 100
        and (type(value) is int or (isinstance(value, Quantity) and isfinite(value._base)))
    ):
        close = [n for n in _numbers.get() if _one_edit(name, n.name)]
        if len(close) == 1 and not isinstance(close[0], Input) and close[0].of == of:
            raise SchemaError(f"no number named {name!r}. Did you mean {close[0].name!r}?")
    raise SchemaError(f"no number named {name!r}. Declare it in numbers")


@typing.overload
def setting(name: str) -> int: ...


@typing.overload
def setting(name: str, of: type[_Q]) -> _Q: ...


@typing.overload
def setting(value: _Setting, /, *, range: tuple[_Setting, _Setting] | None = None, why: str) -> _Setting: ...


@typing.overload
def setting() -> Any: ...


def setting(name: str | Value | None = None, of: type[_Q] | None = None, **options: object) -> Quantity | int | None:
    """Read a named Input during a judgement.

    Omit `of` to get a count or give the declared quantity type, for
    example `setting("min_run_mm", Length)`. An undeclared name, a limit
    or a mismatched type raises SchemaError.
    """
    if not isinstance(name, str):
        return name
    value = core.rule_input(_slot(name, of, False))
    return of.of_base(value) if of else int(value)


def also(name: str, value: Value) -> None:
    """Supply a measurement for an additional limit at the same place.

    Give its declared name and a whole count or a matching finite quantity.
    A repeated reading, wrong type or unknown name raises SchemaError.
    """
    of = type(value) if isinstance(value, Quantity) else None
    slot = _slot(name, of, True, value=value)
    if of is None and type(value) is not int:
        raise SchemaError(f"Supply a whole number for the additional reading {name}")
    if isinstance(value, Quantity) and not isfinite(value._base):
        raise SchemaError(f"Supply a finite number for the additional reading {name}")
    if core.rule_also(slot, value._base if isinstance(value, Quantity) else value) < 0:
        raise SchemaError(f"invalid or repeated measurement for {name}")


_First = TypeVar("_First", bound=Thing)
_Second = TypeVar("_Second", bound=Thing)
_Args = ParamSpec("_Args")


@dataclass(frozen=True)
class _Pairs(Generic[_First, _Second]):
    first: type[_First]
    second: type[_Second]
    within: Length


@typing.overload
def pairs(first: type[_First], /, *, within: Length) -> _Pairs[_First, _First]: ...


@typing.overload
def pairs(first: type[_First], second: type[_Second], /, *, within: Length) -> _Pairs[_First, _Second]: ...


def pairs(
    first: type[Thing], second: type[Thing] | None = None, /, *, within: Length | None = None
) -> _Pairs[Any, Any]:
    """Judge nearby things together in a plain rule.

    With `each=pairs(Post, within=meters(1))`, take two posts in increasing
    map id order. Each distinct pair at most one metre apart is judged once.
    With `pairs(Post, Slide, within=meters(2))`, take a post then a slide,
    regardless of their ids. The search includes its boundary.

    Both kinds need a drawing and must be disjoint if given separately.
    Missing optional drawings have the same effect as in `near`. For a
    single kind the shorter of the two local projections determines
    membership and the distance reading, regardless of the ids.

    Give a positive length for `within`. It sets the reach. Only limits
    compared directly with the pair distance are checked against it.
    Allow another half step for rounded `>` and `<=` comparisons.
    Return a check, decision, skip or gap for the pair. A rule without
    limits can instead emit to the second member and finish with Done().
    """
    if isinstance(first, Property) and first.links:
        raise SchemaError(f"for a link, write each={first!r}")
    if first is second:
        raise SchemaError("give the same kind just once in pairs")
    for kind in (first, second if second is not None else first):
        if not isinstance(kind, type) or not issubclass(kind, Thing) or not kind.table:
            raise SchemaError("give pairs a kind of the schema, such as Post")
        if kind.shape == "none":
            raise SchemaError(f"{kind.__name__} has no drawing in the schema. Give pairs a kind with a drawing")
    if second is not None and (issubclass(first, second) or issubclass(second, first)):
        parent = second if issubclass(first, second) else first
        raise SchemaError(f"{first.__name__} and {second.__name__} overlap. Use pairs({parent.__name__}, within=…)")
    if type(within) is not Length or within._base <= 0:
        raise SchemaError("give pairs a positive length, such as within=meters(1)")
    return _Pairs(first, second if second is not None else first, within)


class Rule:
    """What `@rule(…)` says about a function. Its text says what it measures, and its first line is the title."""

    def __init__(
        self,
        id: str,
        judge: Judge,
        *,
        version: int,
        limit: AtMost | AtLeast | Band | None,
        numbers: Iterable[Limit] = (),
        each: Any = None,
        reach: Length | None = None,
        horizon: Value | None = None,
        subjects: list[Any] | None = None,
    ) -> None:
        self.reasons: tuple[str, ...] = ()
        self.plain = subjects is not None
        self.id = id
        self.judge = judge
        self.version = version
        self.limit = limit
        self.numbers = tuple(numbers)
        self._received: dict[str, str] = {}
        self.distance_limits: list[str] = []
        self.pair = each if isinstance(each, _Pairs) else None
        if self.pair:
            if not self.plain:
                raise SchemaError("use pairs with a plain rule returning Result")
            if reach is not None or horizon is not None:
                raise SchemaError("within sets the search bounds for pairs. Leave out reach and horizon")
            reach = self.pair.within
        #: How far from what it judges it may look with `near`.
        self.reach = reach
        self.horizon = horizon
        #: The kind that is judged, or the one that a link begins at.
        self.kind: type[Thing]
        self.link: Property | None
        self.kind, self.link = _judged(judge, each, subjects)
        self.text = inspect.getdoc(judge) or ""
        if not self.text:
            raise SchemaError(f"`{judge.__name__}` does not say what it measures: write a text below its first line")


_Plain = TypeVar("_Plain", bound=Callable[..., "Result"])


class _PairDecorator(Protocol[_First, _Second]):
    def __call__(
        self, judge: Callable[Concatenate[_First, _Second, _Args], Result], /
    ) -> Callable[Concatenate[_First, _Second, _Args], Result]: ...


@typing.overload
def rule(
    id: str,
    *,
    version: int,
    limit: AtMost | AtLeast | Band,
    numbers: Iterable[Limit] = (),
    each: Any = None,
    reach: Length | None = None,
    horizon: Value | None = None,
    severity: Severity | None = None,
    trial: bool | None = None,
    when: Timing | None = None,
    exceptions: list[When] | None = None,
) -> Callable[[_Judge], _Judge]: ...


@typing.overload
def rule(
    id: str,
    *,
    version: int,
    each: _Pairs[_First, _Second],
    severity: Severity | None = None,
    trial: bool | None = None,
    when: Timing | None = None,
    exceptions: list[When] | None = None,
) -> _PairDecorator[_First, _Second]: ...


@typing.overload
def rule(
    id: str,
    *,
    version: int,
    each: Thing | tuple[Thing, ...] | Property | None = None,
    reach: Length | None = None,
    horizon: Value | None = None,
    severity: Severity | None = None,
    trial: bool | None = None,
    when: Timing | None = None,
    exceptions: list[When] | None = None,
) -> Callable[[_Plain], _Plain]: ...


def rule(
    id: str,
    *,
    version: int,
    limit: AtMost | AtLeast | Band | None = None,
    numbers: Iterable[Limit] = (),
    each: Any = None,
    reach: Length | None = None,
    horizon: Value | None = None,
    severity: Severity | None = None,
    trial: bool | None = None,
    when: Timing | None = None,
    exceptions: list[When] | None = None,
) -> Callable[..., Any]:
    """Declare which things a Python function measures and how to compare its result.

    The first annotated parameter selects the kind. For a link, give both
    ends as parameters and name the forward property in `each`. Keep one
    decorated function per file. Set severity here and value and why on each limit
    or put all settings in a TOML file with the same stem. The loader reads
    literal settings directly from source. The decorator returns the original function.

    :param id: Unique name used in reports, for example `"tree.load"`.
    :param version: Rule revision. Change it when the meaning changes.
    :param limit: Comparison for the main measurement.
    :param numbers: Additional limits and inputs for `also` and `setting`.
    :param severity: Default severity of a finding.
    :param trial: Report results separately during review.
    :param when: Tell the host when to run the rule.
    :param exceptions: Places where other limits or severity apply.
    :param each: A link such as `Slide.posts`, or nearby `pairs(Post, within=meters(1))`.
    :param reach: Maximum search extent from the judged subject, as a Length.
    :param horizon: Declared stopping distance or number of steps for a bounded search.
    :raises SchemaError: For an invalid declaration, including missing rule text
        or a function whose annotations do not identify the subjects.
    """
    # Capture values at the call, before a later statement can mutate a condition or a range.
    numbers = tuple(numbers)
    options = dict(severity=severity, trial=trial, when=when, exceptions=exceptions)
    values: dict[str, Any] = {k: v for k, v in options.items() if v is not None}
    if limit is None:

        def pending(judge: _Plain) -> _Plain:
            if hasattr(judge, _NOTE):
                raise SchemaError(f"{id} is a rule already")
            # An imported module can survive an edit. Never combine its old
            # measuring function with the signature from the newer file.
            path = Path(judge.__code__.co_filename)
            digest = core.digest(path.read_bytes()) if path.is_file() else None
            setattr(judge, _NOTE, _Signature(id, version, each, reach, horizon, snapshot(values), judge, digest))
            return judge

        return pending
    limits = (limit, *numbers)
    if values or any(isinstance(n, Limit) and Limit._defaults(n) for n in limits):
        for i, number in enumerate(limits):
            path = "limit" if i == 0 else f"numbers[{i - 1}]"
            cls = type(number)
            if cls not in (AtMost, AtLeast, Above, Below, Input, Band):
                values[path] = f"{cls.__module__}.{cls.__qualname__}"
                continue
            values[path] = cls.__name__
            values[path + ".name"] = number.name
            if number.upper is not None:
                values[path + ".upper"] = number.upper
            if number.of is not None:
                unit = number.of
                values[path + ".of"] = (
                    unit.__name__ if unit is Length or unit.__name__ != "Length" else f"{unit.__module__}.Length"
                )
            if number.exact is not None:
                values[path + ".exact"] = number.exact
            for key, value in Limit._defaults(number).items():
                values[f"{path}.{key}"] = value
    received = snapshot(values)

    def note(judge: _Judge) -> _Judge:
        if not isinstance(judge, types.FunctionType):
            raise SchemaError(f"{id}: `@rule(…)` stands above a function")
        code = judge.__code__
        try:
            if hasattr(judge, _NOTE):
                raise SchemaError(f"`{judge.__name__}` is a rule already")
            before = getattr(judge.__globals__.get(judge.__name__), _NOTE, None)
            # A file that is loaded again meets itself.
            if (
                isinstance(before, Rule)
                and before.judge.__code__.co_filename == code.co_filename
                and (before.id, before.judge.__code__.co_firstlineno) != (id, code.co_firstlineno)
            ):
                raise SchemaError(f"the file has a rule `{judge.__name__}` already: {before.id}. Nobody would judge it")
            made = Rule(
                id, judge, version=version, limit=limit, numbers=numbers, each=each, reach=reach, horizon=horizon
            )
        except SchemaError as wrong:
            raise SchemaError(f"{code.co_filename}:{code.co_firstlineno}: {id}: {wrong}") from None
        made._received = received
        setattr(judge, _NOTE, made)
        return judge

    return note


@dataclass
class _Signature:
    id: str
    version: int
    each: Any
    reach: Length | None
    horizon: Value | None
    received: dict[str, str]
    judge: Callable[..., Result]
    digest: str | None

    def bind(self, module: types.ModuleType, author: Settings | None) -> Rule:
        if not author or not author.subjects or author.tree is None:
            raise SchemaError(f"{self.id}: a plain check needs a checked source signature")
        if self.digest != author.digest:
            raise SchemaError(f"{self.id}: the source changed after import. Reload the rule")
        directions = {"AtMost": AtMost, "AtLeast": AtLeast, "Below": Below, "Above": Above}
        declarations: list[Limit] = []
        for key, number in author.signature.items():
            of = None
            is_height = number.kind is not None and vars(module).get(number.of) is Height
            if is_height:
                of = Length
            elif number.of != "int":
                of = vars(module).get(number.of)
                if not isinstance(of, type) or not issubclass(of, Quantity) or of.__name__ != number.of:
                    raise SchemaError(f"{key}: {number.of} must be a quantity")
            kind = directions[number.kind] if number.kind else Input
            exact = number.exact if number.kind and of else None
            declared = kind(key, of, exact=exact)
            if step := number.round_to:
                count, denominator = step.ratio()
                declared._round_to = {"count": count, "unit": step.unit, "ties": "away_from_zero"}
                if denominator != 1:
                    declared._round_to["denominator"] = denominator
            declared._height = is_height
            declarations.append(declared)
        first = declarations.pop(0) if declarations and not isinstance(declarations[0], Input) else None
        assert first is None or isinstance(first, (AtMost, AtLeast))
        made = Rule(
            self.id,
            typing.cast(Judge, self.judge),
            version=self.version,
            each=self.each,
            reach=self.reach,
            horizon=self.horizon,
            limit=first,
            numbers=declarations,
            subjects=[vars(module).get(key) for key in author.subjects],
        )
        made.reasons = tuple(
            dict.fromkeys(
                call.args[0].value
                for call in ast.walk(author.tree)
                if isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id in ("Skip", "Fail")
                and call.args
                and isinstance(call.args[0], ast.Constant)
                and isinstance(call.args[0].value, str)
            )
        )
        made.distance_limits = [key for key, number in author.signature.items() if number.pair_distance]
        made._received = self.received
        return made


def rules_in(module: types.ModuleType, author: Settings | None = None) -> list[Rule]:
    """The rules that stand in a file, and not those that it imports."""
    found: dict[int, Rule] = {}
    for one in vars(module).values():
        note = getattr(one, _NOTE, None)
        if getattr(one, "__module__", "") != module.__name__:
            continue
        if isinstance(note, _Signature):
            note = note.bind(module, author)
        if not isinstance(note, Rule):
            continue
        if note.judge is not one:
            # Something took the function, and gave another one that has its note.
            raise SchemaError(f"{module.__file__}: {note.id}: something changes the function after `@rule(…)`")
        # One function can have two names.
        found[id(note)] = note
    return list(found.values())


#: Where a function keeps what `@rule(…)` says about it. Nothing is registered anywhere else.
_NOTE = "__rule__"


def _judged(judge: Judge, each: Any, kinds: list[Any] | None = None) -> tuple[type[Thing], Property | None]:
    """Plain checks supply the subjects from source. Legacy rules use the decorated function."""
    named = f"`{judge.__name__}`"
    if kinds is None:
        try:
            hints = typing.get_type_hints(judge)
        except NameError as wrong:
            raise SchemaError(f"a type in {named}: {wrong}") from None
        taken = inspect.signature(judge).parameters
        if any(one.kind is one.KEYWORD_ONLY for one in taken.values()):
            raise SchemaError(f"{named} gets what it judges without a name: leave out the `*`")
        kinds = [hints.get(name) for name in taken]
    if len(kinds) not in (1, 2) or not all(isinstance(kind, type) and issubclass(kind, Thing) for kind in kinds):
        raise SchemaError(
            f"{named} takes what it judges, with its type, such as `slide: Slide`, or both ends of a link"
        )
    first = typing.cast(type[Thing], kinds[0])
    if isinstance(each, _Pairs):
        if kinds != [each.first, each.second]:
            raise SchemaError(f"{named} takes {each.first.__name__} then {each.second.__name__} for this pair")
        return first, None
    if len(kinds) == 1:
        if each is not None:
            raise SchemaError(f"{named} takes one {first.__name__}, so leave out `each=`")
        if not first.table:
            raise SchemaError(f"{first.__name__} is no kind of a schema. A rule is on one of those")
        return first, None
    if not (isinstance(each, Property) and each.links):
        own = [one for one in vars(first).values() if isinstance(one, Property)]
        joins = [one for one in own if one.links and one.type is kinds[1]]
        link = f": `each={joins[0]!r}`" if len(joins) == 1 else ", such as `each=Slide.ladders`"
        if isinstance(each, Property) and (turned := each.reverse_of):
            ends = f"the {turned.owner.__name__} first, then the {turned.type.__name__}"
            link = f". {each!r} is turned around. Take {ends}, and write each={turned!r} on @rule"
        raise SchemaError(f"{named} takes two things, so say which link joins them{link}")
    if first is not each.owner:
        raise SchemaError(f"{each!r} begins at a {each.owner.__name__}, and {named} takes a {first.__name__} first")
    second = typing.cast(type[Thing], kinds[1])
    if second is not each.type:
        raise SchemaError(f"{each!r} leads to a {each.type.__name__}, and {named} takes a {second.__name__} there")
    return first, each


class Measured:
    """A whole count or quantity for the engine to compare with the rule's limit.

    Return `Measured(tree.apples)` for a count. Use `Measured.nothing()`
    to skip the main comparison. Methods such as `at` update this object
    and return it, so they can be chained.
    """

    __slots__ = ("value", "place", "shown", "_bound")

    def __init__(self, value: Value | None) -> None:
        self.value = value
        self.place: Ground | None = None
        self.shown: dict[str, Ground] = {}
        self._bound: tuple[int, int, int] | typing.Literal["search"] | None = None

    def so_far(self) -> Measured:
        """Use completed searches as a lower bound after `near_if_covered` returned None.

        Without an uncovered search the bound is invalid and raises SchemaError
        when sent. Never count an uncovered search as empty.
        """
        if self._bound is not None or self.value is None:
            raise SchemaError("give one bound on a measurement")
        self._bound = "search"
        return self

    def lower_bound(self, reason: str, about: Thing) -> Measured:
        """Report a minimum when completing the work could only increase the value.

        Give a gap reason and the affected thing. If the bound cannot settle
        the comparison, the reader sees that gap. An invalid reason, a second
        bound or a missing measurement raises SchemaError.
        """
        return self._limit(1, reason, about)

    def upper_bound(self, reason: str, about: Thing) -> Measured:
        """Report a maximum when completing the work could only decrease the value.

        Give the gap reason and the affected thing as for `lower_bound`.
        Only one bound is allowed. A second raises SchemaError.
        """
        return self._limit(-1, reason, about)

    def _limit(self, direction: int, reason: str, about: Thing) -> Measured:
        if self._bound is not None or self.value is None:
            raise SchemaError("give one bound on a measurement")
        if reason == "horizon":
            code = 10
        elif reason in NoVerdict.REASONS and reason != "not_in_data":
            code = NoVerdict.REASONS.index(reason)
            if code >= 6:
                code += 2
        else:
            raise SchemaError("unknown reason for a bound")
        self._bound = direction, code, about._n
        return self

    def _send_bound(self) -> None:
        if self._bound == "search":
            if core.search_bound() < 0:
                raise SchemaError("so_far needs an uncovered search")
        elif self._bound and core.rule_bound(*self._bound) < 0:
            raise SchemaError("invalid bound")

    @classmethod
    def nothing(cls) -> Measured:
        """Finish without a main comparison.

        This contributes no passing key. Measurements already sent with
        `emit` still count. Use a gap for a required reading you cannot obtain.
        """
        return cls(None)

    def at(self, place: Ground) -> Measured:
        """Pin a finding to this place.

        The default is the subject's first position.
        When no kind in the key declares geometry, the default gives no pin.

        Use a place from the current judgement. A coordinate tuple or other
        value that is not a Ground raises SchemaError.
        """
        self.place = _place(place)
        return self

    def show(self, **places: Ground) -> Measured:
        """Label extra places on the finding, for example `.show(end=line.end())`.

        Each keyword value must be a Ground or the call raises SchemaError.
        """
        for name, place in places.items():
            self.shown[name] = _place(place)
        return self


class Checked(Measured):
    """The answer from `check`. Use `-> Checked` on a helper that always returns a check."""


class Pass(Measured):
    """Return `Pass()` when the evidence satisfies a rule without limits.

    For example, use `return Pass() if known else Fail("survey missing", at=chute)`
    when the rule requires a survey. Use `Gap` if the evidence cannot settle the question.
    """

    def __init__(self) -> None:
        super().__init__(None)


class Fail(Measured):
    """Return a finding with a reason in a rule without limits.

    Write a literal such as `Fail("survey missing", at=chute)`. The reason
    must be visible on one line, fit in 512 UTF-8 bytes and contain
    no control characters. A line pins its start. Use a place to choose
    another pin or a named argument such as `end=chute.end()` to show a witness.
    """

    def __init__(
        self, reason: str, /, *, at: Ground | Point | Line | None = None, **shown: Ground | Point | Line
    ) -> None:
        super().__init__(None)
        if not core.valid_reason(reason):
            raise SchemaError(
                "Fail needs a visible reason on one line, up to 512 UTF-8 bytes without control characters"
            )
        self.why = reason
        if at is not None:
            self.at(_point(at))
        self.show(**{label: _point(place) for label, place in shown.items()})


class Skip(Measured):
    """Return `Skip("short ride")` when the rule does not apply to this subject.

    Give a literal reason with the same restrictions as for `Fail`. Use
    `--record-skips` to include the key, subjects and reason in the report.
    A skip gives no pass, finding or gap. Format 3 has no recorded reasons.
    """

    def __init__(self, why: str) -> None:
        if not core.valid_reason(why):
            raise SchemaError(
                "Skip needs a visible reason on one line, up to 512 UTF-8 bytes without control characters"
            )
        super().__init__(None)
        self.why = why


class Done(Measured):
    """Return `Done()` after the loop that sends individual answers with `emit`.

    This finishes the rule even when the loop found no partners.
    """

    def __init__(self) -> None:
        super().__init__(None)


@dataclass(frozen=True)
class Gap:
    """Report missing evidence that prevents a verdict.

    Give the gap reason and the affected thing, as in
    `return Gap("missing_link", frame)`. A gap counts as neither a pass
    nor a finding.
    """

    reason: str
    about: Thing


#: A plain rule returns a check, a decision, a skip, a gap or `Done()` after sending answers with `emit`.
Result = Checked | Pass | Fail | Skip | Done | Gap

_reasons: ContextVar[tuple[str, ...]] = ContextVar("reasons")


def _decision(answer: Pass | Fail | Skip) -> tuple[int, int, int]:
    if isinstance(answer, Pass):
        return 3, -1, -1
    return (
        5 if isinstance(answer, Skip) else 4,
        _reasons.get().index(answer.why),
        -1 if answer.place is None else answer.place._n,
    )


def _point(place: Ground | Point | Line) -> Ground:
    if isinstance(place, Line):
        return place.start()
    return place.place() if isinstance(place, Point) else place


def check(
    first: Comparison,
    /,
    *others: Comparison,
    at: Ground | Point | None = None,
    could_grow: Gap | None = None,
    **places: Ground | Point,
) -> Checked:
    """Compare each reading with its limit in one answer.

    Give every limit exactly once, separated by commas, as in
    `return check(start <= max_start_mm, end <= max_end_mm)`.
    All comparisons must hold to pass. The first limit in the signature
    leads the finding even if you write the comparisons in another order.

    Use `at=post` to pin the finding and a named place such as `beside=other`
    to show a second location. For a single reading that can only increase,
    supply `could_grow=Gap(reason, about)` to report that gap if the reading
    so far cannot settle the comparison.
    """
    additional = [number.name for number in _numbers.get() if not isinstance(number, Input)]
    values: dict[str, Value] = {}
    for pair in (first, *others):
        if not isinstance(pair, Comparison) or pair.limit.name in values:
            raise SchemaError("give check(…) one comparison per limit")
        if pair.reading is None:
            raise SchemaError(f"{pair.limit.name} needs a reading. Test for None before check(…)")
        if pair.limit.of is Slope and isinstance(pair.reading, (float, int)):
            raise SchemaError("A Slope limit needs slope(fall, run) for a grade, or pct(5) for five percent.")
        if pair.limit.of is Length and isinstance(pair.reading, AreaSize):
            raise SchemaError("Use one side for a length, or compare the area with m2(5).")
        if isinstance(pair.reading, Height) != pair.limit._height and not isinstance(pair.limit, _Fits):
            raise SchemaError(_HEIGHT_ADVICE)
        values[pair.limit.name] = pair.reading.above_datum() if isinstance(pair.reading, Height) else pair.reading
    for key in additional:
        if key not in values:
            raise SchemaError(f"this check leaves out {key}")
        also(key, values.pop(key))
    if len(values) != 1:
        raise SchemaError("give check(…) one comparison per limit")
    result = Checked(next(iter(values.values())))
    if could_grow is not None:
        result.lower_bound(could_grow.reason, could_grow.about)
    if at is not None:
        result.at(_point(at))
    result.show(**{key: _point(place) for key, place in places.items()})
    return result


def distance(a: Ground | Point | Line | Area, b: Ground | Thing) -> Length:
    """Return the shortest distance between two places or drawings, ignoring height.

    For example, `distance(frame.start(), post)` measures from the start
    of the frame to the post. A point supplies its place. An area includes
    its interior.
    """
    return a.distance_to(b)


class _SurveyedLine(Protocol):
    @property
    def geometry(self) -> GeoLineZ | GeoLineMaybeZ: ...


def height_at(line: _SurveyedLine, place: Ground) -> Height:
    """Read the surveyed height at a place on a line, interpolating between vertices.

    For the starting height use `height_at(chute, chute.start())`.
    A missing sample needed for the reading raises NoVerdict with reason
    `missing_height`.
    """
    return Height(line.geometry.height_at(place))


def knows_height(line: _SurveyedLine, place: Ground) -> bool:
    """Return whether the survey can give a height here, even between vertices.

    Test this before calling `height_at` if the rule can use other evidence
    when the height is missing.
    """
    return line.geometry.knows_height(place)


def logarithm(value: float, thing: Thing) -> float:
    """Return the natural logarithm of a positive number.

    For zero or negative input raise NoVerdict with an arithmetic gap
    about `thing`.
    """
    if value <= 0.0:
        raise NoVerdict("arithmetic", thing)
    return log(value)


def square_root(value: float, thing: Thing) -> float:
    """Return the nonnegative square root.

    A negative input raises NoVerdict with an arithmetic gap about `thing`.
    """
    if value < 0.0:
        raise NoVerdict("arithmetic", thing)
    return sqrt(value)


_emitted_type: ContextVar[type[Quantity] | type[int] | type[Pass]] = ContextVar("emitted_type")


def _check_emission(status: int) -> None:
    if status < 0:
        # The judge adds the file and line of the caller.
        raise ValueError(core.rule_error() or "invalid measurement in emit")


def emit(other: Thing, measured: Measured | Callable[[], Measured | Gap], along: Ground | None = None) -> None:
    """Give a separate answer for this other thing. In a plain rule finish with Done().

    Give a zero-argument lambda to keep an unanswered read on this partner.
    For repeated visits give a distinct place along the first judged thing.
    Raises SchemaError if used outside a judgement or with the wrong type.
    """
    expected = _emitted_type.get(None)
    if expected is None:
        raise SchemaError("emit belongs inside a judgement")
    target = other._n
    if callable(measured):
        _check_emission(core.emit_begin(target, -1 if along is None else _place(along)._n))
        target = -1
        try:
            answer = measured()
            if isinstance(answer, Gap):
                raise NoVerdict(answer.reason, answer.about)
            measured = answer
        except Unknown as gap:
            _check_emission(core.emit_gap(gap.AS_SAID, 0, gap.said, -1))
            return
        except NoVerdict as gap:
            about = gap.about.id if isinstance(gap.about, Thing) else str(gap.about)
            _check_emission(core.emit_gap_said(gap.reason, about))
            return
        except ZeroDivisionError as error:
            if not _divided_by_zero(error):
                raise
            _check_emission(core.emit_gap_said("arithmetic", other.id))
            return
    elif along is not None:
        raise SchemaError("for a station use emit(other, lambda: Measured(value), place)")
    if isinstance(measured, (Pass, Fail, Skip)):
        _check_emission(core.emit_decided(target, *_decision(measured)))
        for name, place in measured.shown.items():
            _check_emission(core.emit_show_said(name, place._n))
        return
    if not isinstance(measured, Measured):
        raise SchemaError("emit needs a measurement")
    value = measured.value
    if value is None or type(value) is not expected:
        raise SchemaError(f"emit needs a measurement of type {expected.__name__}")
    base = value._base if isinstance(value, Quantity) else value
    measured._send_bound()
    _check_emission(core.emit(target, base, -1 if measured.place is None else measured.place._n))
    for name, place in measured.shown.items():
        if core.emit_show_said(name, place._n) < 0:
            raise SchemaError(f"emit shows no place at {name}")


def _place(given: Ground) -> Ground:
    if not isinstance(given, Ground):
        raise SchemaError(f"a finding points at a place, such as `slide.start()`, not at {given!r}")
    return given


class Drawn:
    """One example row. Use `draw` with a generated kind and a unique string id.

    Positions here are local offsets in metres. Named values follow the schema.
    """

    def __init__(self, kind: type[Thing], id: str, values: dict[str, Any]) -> None:
        self.kind = kind
        self.id = id
        self.values = values


def draw(kind: type[Thing], id: str, positions: list[tuple[float, float]] | None = None, /, **values: Any) -> Drawn:
    """Put an example row at local offsets in metres east and north.

    Use a generated kind and a unique id. A point takes one pair, for
    example `draw(Tree, "A", [(0, 0)], apples=3)`. A line takes ordered
    vertices. An area closes itself. With a named drawing use its column
    name in `values`. Heights follow the declared survey unit.

    Omit unknown properties. Passing both a positional drawing and the
    same named geometry, or several positions for a point, raises SchemaError.
    """
    from loxodrome.rules.drawing import GeoLineMaybeZ, GeoPoint, GeoPolygon

    if positions:
        column = next((p for p in kind.schema.of(kind) if issubclass(p.type, Geometry)), None)
        if column is None or column.name in values:
            raise SchemaError(f"{id}: no free geometry property")
        path: Any = positions
        if column.type is GeoPoint:
            if len(positions) != 1:
                raise SchemaError(f"{id}: a point takes one position")
            path = positions[0]
        elif column.type is GeoPolygon:
            path = {"shell": positions}
        elif column.type is GeoLineMaybeZ:
            path = [(*one, None) for one in positions]
        values[column.name] = path
    return Drawn(kind, id, values)


class Example:
    """Name a small map and list its expected findings and gaps.

    Give `things` as drawings or groups of drawings. Put one `fails` or
    `no_verdict` after them per expected answer. With neither, expect no
    findings or gaps. A skipped comparison also satisfies that expectation.
    Set `north_up=True` for a rule that depends on north. Otherwise the
    test can turn the example at different locations.
    """

    def __init__(
        self, name: str, things: list[Drawn] | list[list[Drawn]], *expect: Expected, north_up: bool = False
    ) -> None:
        self.name = name
        self.north_up = north_up
        self.things: list[Drawn] = []
        for one in things:
            self.things.extend(one if isinstance(one, list) else [one])
        self.expect = expect


class Expected:
    """What an example expects of one thing or link."""

    def __init__(
        self,
        on: str,
        value: Quantity | float | str | None,
        at: tuple[float, float] | None,
        reason: str,
        shown: dict[str, tuple[float, float]] | None = None,
    ) -> None:
        self.on = on
        self.value = value
        self.at = at
        self.reason = reason
        self.shown = shown or {}
        self.limit: str | None = None
        self.tolerance: Quantity | None = None

    def within(self, tolerance: Quantity) -> Expected:
        """Allow this much variation in the expected reading of a drawing. The verdict must still match."""
        self.tolerance = tolerance
        return self

    def breaking(self, name: str) -> Expected:
        """Require this particular limit in the finding."""
        self.limit = name
        return self


def fails(
    on: str, value: Quantity | float | str, *, at: tuple[float, float] | None = None, **shown: tuple[float, float]
) -> Expected:
    """Expect a finding on a subject, link or emitted key.

    Use `"A"` or `"A/B"` without the rule prefix. Give a whole count or a
    quantity such as `mm(299)`, or the literal failure reason for a decision.
    Omit `at` to require a finding without
    a pin when no kind in the key declares geometry. The pin `at` and any named places from
    `show` are local (east, north) pairs in metres. Use `.breaking(name)`
    to check which of several limits broke. An exact limit can expect
    `mm(1500.3)`. Use `.within(mm(0.2))` to allow variation in that
    reading while still requiring a finding.
    """
    return Expected(on, value, at, "", shown)


def no_verdict(on: str, reason: str) -> Expected:
    """Expect a gap on a subject or pair. Give the reason exactly as reported.

    For example, `no_verdict("C", "missing_value")` expects a missing
    property. It differs from a rule that deliberately measures nothing.
    """
    return Expected(on, None, None, reason)


def section(schema: Schema, rule: Rule, examples: list[Example], measures: Iterable[str] = ()) -> str:
    """What a rule says about itself, without the file beside it."""

    def declaration(n: Limit) -> dict[str, Any]:
        if n.of is not None:
            name = n.of.__name__
            own = getattr(schema.module, name, None)
            if isinstance(own, type) and issubclass(own, Quantity) and own is not n.of and own.units != n.of.units:
                raise SchemaError(f"{n.name}: the schema's {name} and the built-in {name} cannot mix")
        data: dict[str, Any] = dict(
            name=n.name, upper=n.upper, stricter=n.stricter, break_at=n.break_at, of=n.of and n.of.__name__
        )
        if n.exact is not None:
            data["exact"] = n.exact
        if n._round_to is not None:
            data["round_to"] = n._round_to
        return data

    said: dict[str, Any] = {
        "format": 4,
        "words_of_core": core.WORDS_OF_CORE,
        "schema": json.loads(schema.layout)["digest"],
        "rule": {
            "id": rule.id,
            "version": rule.version,
            "text": rule.text,
            "kind": rule.kind.table,
            "link": rule.link and rule.link.name,
            **({"limit": declaration(rule.limit)} if rule.limit else {}),
            "numbers": [declaration(n) for n in rule.numbers],
            **({} if rule.horizon is None else {"horizon": _plain(rule.horizon)}),
            **({} if rule.reach is None else {"reach": _plain(rule.reach)}),
        },
        "examples": [
            {
                "name": one.name,
                "things": [
                    {
                        "kind": thing.kind.table,
                        "id": thing.id,
                        "values": {name: _plain(value) for name, value in thing.values.items()},
                    }
                    for thing in one.things
                ],
                "expect": [_expected(expected) for expected in one.expect],
                **({"north_up": True} if one.north_up else {}),
            }
            for one in examples
        ],
    }
    if rule.reasons:
        said["texts"] = rule.reasons
    if rule.pair is not None:
        # The compiler lists this search among the module's imports.
        said["reads"] = ["near_pair"]
    if rule.distance_limits:
        said["rule"]["distance_limits"] = rule.distance_limits
    if any(not p.required and issubclass(p.type, Geometry) for p in schema.properties):
        said["requires_optional_drawings"] = True
    if called := editions(schema, measures):
        said["measures"] = called
    return json.dumps(said, allow_nan=False, default=_no_value)


def _no_value(value: object) -> None:
    raise SchemaError(f"an example has {value!r}. Write a quantity, a number, a text, or the id of a thing")


def _expected(one: Expected) -> dict[str, Any]:
    if one.value is None:
        return {"on": one.on, "reason": one.reason}
    return {
        **({"limit": one.limit} if one.limit else {}),
        **({"tolerance": _plain(one.tolerance)} if one.tolerance is not None else {}),
        "on": one.on,
        **({"reason": one.value} if isinstance(one.value, str) else {"value": _plain(one.value)}),
        "at": one.at,
        "shown": one.shown,
    }


def _plain(value: Any) -> Any:
    """A quantity in its smallest unit, with its name. Everything else is JSON already."""
    if isinstance(value, (list, tuple)):
        if len(value) == 3 and isinstance(value[2], Length) and hasattr(value[2], "_given"):
            count, unit = value[2]._given
            return [_plain(value[0]), _plain(value[1]), {"count": count, "unit": unit, "of": "Length"}]
        return [_plain(one) for one in value]
    if not isinstance(value, Quantity):
        return value
    unit = min(value.units, key=value.units.__getitem__)
    return {"count": value.count(unit), "unit": unit, "of": type(value).__name__}


__all__ = [
    "Checked",
    "Comparison",
    "Done",
    "Fail",
    "Pass",
    "Gap",
    "Result",
    "Skip",
    "above",
    "at_least",
    "at_most",
    "below",
    "check",
    "distance",
    "height_at",
    "knows_height",
    "limit",
    "AtLeast",
    "AtMost",
    "Above",
    "Band",
    "Below",
    "Input",
    "also",
    "setting",
    "Drawn",
    "Example",
    "Expected",
    "Judge",
    "Limit",
    "Measured",
    "NoVerdict",
    "Rule",
    "Value",
    "draw",
    "emit",
    "fails",
    "logarithm",
    "no_verdict",
    "pairs",
    "rule",
    "rules_in",
    "section",
    "square_root",
]
