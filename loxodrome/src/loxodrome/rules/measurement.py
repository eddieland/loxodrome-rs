"""Measurements that a schema declares and a module of WebAssembly makes: rules in every language ask the same one.

`kinds.py` has a function for each, without a body. It works while a rule
judges, because the module is started anew for each map.
"""

from __future__ import annotations

import ast
import functools
import inspect
import json
import math
import sys
import threading
import types
import typing
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar, cast, override

from loxodrome.rules import core
from loxodrome.rules.errors import NoVerdict, SchemaError
from loxodrome.rules.measure import Place
from loxodrome.rules.quantities import Length, Quantity
from loxodrome.rules.schema import Line, Links, Property, Schema, Thing

_Function = TypeVar("_Function", bound=Callable[..., Any])

#: A whole number from here on is none in a module.
_TOO_LARGE = 1 << 53
#: The same for the number of a thing or a place.
_MOST = 1 << 31
#: From here on it is a line that is not on the map.
_MADE = 1 << 30
_UNKNOWN, _NONE = -1, -2


class Unknown(NoVerdict):
    """A measurement could not know. Why is in the core, and a gap shows that."""

    #: The reason of a gap that says: look at what the measurement said.
    AS_SAID = 6

    def __init__(self, name: str, said: int) -> None:
        Exception.__init__(self, name, said)
        self.reason = "as_said"
        self.about = name
        self.said = said


def measurement(function: _Function) -> _Function:
    """Bind a generated typed declaration to a measurement module.

    Use the decorated name from kinds.py. The annotations specify the
    arguments and result. A call can raise NoVerdict when the measurement
    lacks an input.
    """
    return cast(_Function, Measurement(function))


def engine_word(function: _Function) -> _Function:
    """Bind a generated typed declaration to a built-in engine operation.

    The declaration supplies the argument and result types. No separate
    measurement module is needed.
    """
    return cast(_Function, EngineWord(function))


class Measurement:
    """One that rules can call."""

    def __init__(self, function: Callable[..., Any]) -> None:
        functools.update_wrapper(self, function)
        self.name = function.__name__
        self._function = function

    @functools.cached_property
    def _held(self) -> tuple[list[tuple[str, _Held]], _Held]:
        hints = typing.get_type_hints(self._function)
        gives = _Held(hints.pop("return"))
        return [(name, _Held(kind)) for name, kind in hints.items()], gives

    def __call__(self, *given: Any, **named: Any) -> Any:
        """Ask it. Raises `NoVerdict` if it cannot know."""
        try:
            return self._ask(given, named)
        except NoVerdict:
            raise
        except Exception as wrong:
            # A rule that catches everything would go on without the value, and its verdict would be wrong.
            vars(_now).setdefault("fault", wrong)
            raise

    def _ask(self, given: tuple[Any, ...], named: dict[str, Any]) -> Any:
        takes, gives = self._held
        if named or len(given) != len(takes):
            bound = inspect.signature(self._function).bind(*given, **named)
            given = tuple(bound.arguments[name] for name, _ in takes)
        numbers = [held.out(f"{self.name} takes {name}", one) for (name, held), one in zip(takes, given)]
        # Nobody should get the reason of something that went wrong before.
        core.why()
        number = self._call(numbers)
        if number != number if gives.is_wide else number == _UNKNOWN:
            said = core.why()
            if said < 0:
                raise ValueError(f"{self.name} does not know, and says no reason")
            raise Unknown(self.name, said)
        return gives.back(f"{self.name} gave", number)

    def _call(self, numbers: list[float]) -> float:
        started = getattr(_now, "started", {}).get(self.name)
        if started is None:
            whom = "a rule that judges, and that imports it by this name at the top of its file"
            raise LookupError(f"{self.name} measures only for {whom}")
        try:
            return started.call(self.name, numbers)  # type: ignore[no-any-return]
        except ValueError:
            # The module cannot see why its search was refused, such as a rule without a reach.
            if why := core.near_error():
                raise ValueError(f"{self.name} stopped: {why}") from None
            raise


class EngineWord(Measurement):
    """One that the engine measures itself: it needs no module, and a rule does not say an edition of it."""

    @override
    def _call(self, numbers: list[float]) -> float:
        takes = self._held[0]
        ready = [one if held.is_wide else int(one) for (_, held), one in zip(takes, numbers)]
        return getattr(core, self.name)(*ready)  # type: ignore[no-any-return]


_Near = TypeVar("_Near", bound=Thing)


class _Neighbours(Sequence[_Near]):
    def __init__(self, found: int, kinds: list[type[Thing]]) -> None:
        self.found = found
        self.kinds = kinds

    def __len__(self) -> int:
        return core.list_count(self.found)

    @typing.overload
    def __getitem__(self, at: int) -> _Near: ...

    @typing.overload
    def __getitem__(self, at: slice) -> list[_Near]: ...

    def __getitem__(self, at: int | slice) -> _Near | list[_Near]:
        if isinstance(at, slice):
            return [self[i] for i in range(*at.indices(len(self)))]
        if at < 0:
            at += len(self)
        raw = core.list_at(self.found, at)
        if math.isnan(raw):
            raise IndexError(at)
        one = int(raw)
        return cast(_Near, self.kinds[core.kind(one)](one))


def incoming(thing: Thing, link: Links[_Near], /) -> Links[_Near]:
    """One source per forward entry, including repeats.

    Give a reverse property as in `incoming(post, Post.carries)`. Order is
    concrete kind number, live table row and forward list position.
    Incomplete evidence gives the same gap as reading `post.carries`.
    """
    prop = cast(Property, link)
    if not isinstance(prop, Property) or prop.reverse_of is None or not isinstance(thing, prop.owner):
        raise TypeError("incoming needs a reverse list of this kind")
    found = core.incoming(thing._n, prop.number)
    if found < 0:
        raise prop.missing(thing, "missing_link")
    return tuple(_Neighbours[_Near](found, thing.schema.kinds))


def line_through(places: Iterable[Place], /) -> Line:
    """Join two or more places in order for this judgement. Repeat the first to close.

    Use places from any drawings. Heights remain optional. A path collapsed
    on the plan grid or extending over 20 km from its start raises NoVerdict.
    Fewer than two places or an expired place stops the rule. Neither the
    line nor a place on it can be the origin of a nearby search.
    """
    try:
        line = core.line_new()
        first = None
        count = 0
        for point in places:
            if not isinstance(point, Place):
                raise TypeError("line_through takes places from this judgement")
            count = core.line_extend(line, point._n, point._n)
            if count < 0:
                why = core.why()
                if why < 0:
                    raise ValueError("line_through needs places from this judgement")
                raise Unknown("line_through", why)
            if first is None:
                first = point
        if first is None or count < 2:
            raise ValueError("line_through needs at least two places")
        if core.line_has_extent(line) != 1:
            raise NoVerdict("too_short", core.id_of(core.place_thing(first._n)))
        return Line(line)
    except NoVerdict:
        raise
    except Exception as wrong:
        vars(_now).setdefault("fault", wrong)
        raise


@typing.overload
def near(
    kind: type[_Near], to: Place | Thing, within: Length, /, *, once_per_pair: typing.Literal[False] = False
) -> Sequence[_Near]: ...


@typing.overload
def near(
    kind: type[_Near], to: _Near, within: Length, /, *, once_per_pair: typing.Literal[True]
) -> Iterable[_Near]: ...


def near(kind: type[_Near], to: Place | Thing, within: Length, /, *, once_per_pair: bool = False) -> Iterable[_Near]:
    """Find things of this kind within a plan distance, nearest first.

    Use a generated kind, a Place or Thing, and a Length such as `mm(300)`.
    Searching from a thing excludes itself. Searching from its place can
    return that same thing. Ties use id order. Points in an area have zero
    distance to it. Declare enough `reach` on the rule. An unlocated row
    of the requested kind leaves the matches available. A breach stands,
    but a pass or empty return becomes a gap naming that row.

    In a direct `for` loop, use `once_per_pair=True` when judging every
    member of the same kind. Only neighbours with a larger id are yielded.
    Leave it out when each subject needs all its neighbours.

    A missing table, an incomplete survey or a rejected row can raise
    NoVerdict, including during iteration. A prefix can still be usable.
    Wrong argument types raise TypeError. Use inside a judgement only.
    """
    result = _near(kind, to, within, False)
    assert result is not None
    if once_per_pair:
        if not isinstance(to, kind):
            raise SchemaError("once_per_pair needs a thing of the kind being searched")
        return (other for other in result if to.precedes(other))
    return result


def near_drawn(kind: type[_Near], to: Place | Thing, within: Length, /) -> Sequence[_Near]:
    """Search only drawn neighbours. The centre still needs a place.

    This allows a pass despite unlocated members of the requested kind.
    Missing tables, rejected rows and survey edges still matter as for `near`.
    """
    result = _near(kind, to, within, False, drawn=True)
    assert result is not None
    return result


def near_if_covered(kind: type[_Near], to: Place | Thing, within: Length, /) -> Sequence[_Near] | None:
    """Search as for `near`, returning None if the survey cannot cover the search.

    Unlocated rows still prevent a pass. None keeps a pending gap.
    Use `Measured(n).so_far()` only when the completed searches prove a
    lower bound. Other missing data can still raise NoVerdict.
    """
    return _near(kind, to, within, True)


def _near(
    kind: type[_Near], to: Place | Thing, within: Length, if_covered: bool, *, drawn: bool = False, pair: bool = False
) -> Sequence[_Near] | None:
    try:
        kinds: list[type[Thing]] = _now.kinds if hasattr(_now, "kinds") else []
        if not (isinstance(kind, type) and issubclass(kind, Thing) and kind.table):
            raise TypeError(f"near takes a kind of the schema first, and not {kind!r}")
        if not (isinstance(to, (Place, Thing)) and type(within) is Length):
            raise TypeError(f"near takes a place or a thing and then a length, and not {to!r} and {within!r}")
        if not kinds:
            raise LookupError("near finds something only for a rule that judges")
        numbers = core.list_new()
        for number, one in enumerate(kinds):
            if issubclass(one, kind):
                core.list_add(numbers, number)
        core.why()
        find: Callable[[int, int, float], int]
        if pair:
            find = core.near_pair
        elif drawn:
            find = core.near_place_drawn if isinstance(to, Place) else core.near_thing_drawn
        elif if_covered:
            find = core.near_place_if_covered if isinstance(to, Place) else core.near_thing_if_covered
        else:
            find = core.near_place if isinstance(to, Place) else core.near_thing
        found = find(to._n, numbers, within._base)
        if found == _NONE:
            return None
        if found >= 0:
            return _Neighbours(found, kinds)
        if (said := core.why()) >= 0:
            raise Unknown("near", said)
        raise ValueError(core.near_error() or f"near needs a place from this judgement to search {within!r}")
    except NoVerdict:
        raise
    except Exception as wrong:
        vars(_now).setdefault("fault", wrong)
        raise


class _Held:
    """What goes in or comes out, by its type, and how a number stands for it."""

    def __init__(self, type_: Any) -> None:
        self.optional = False
        if isinstance(type_, types.UnionType) or typing.get_origin(type_) is typing.Union:
            [type_] = [one for one in typing.get_args(type_) if one is not type(None)]
            self.optional = True
        self.several = typing.get_origin(type_) is not None
        self.type = typing.get_args(type_)[0] if self.several else type_
        self.is_wide = not self.several and (self.type in (int, float) or issubclass(self.type, Quantity))

    def out(self, what: str, value: Any) -> float:
        """The number for a value."""
        if not self.several:
            return self._one_out(what, value)
        if not isinstance(value, Iterable):
            raise TypeError(f"{what}: several {self.type.__name__}, and not {value!r}")
        numbers = [self._one_out(what, one) for one in value]
        made = core.list_new()
        for number in numbers:
            core.list_add(made, number)
        return made

    def back(self, what: str, number: float) -> Any:
        """The value for a number that is known."""
        if self.several:
            count = core.list_count(int(number))
            if count < 0:
                raise ValueError(f"{what} {number:g}, which is the number of no list")
            return [self._one_back(what, core.list_at(int(number), at)) for at in range(count)]
        if self.optional and number == (math.inf if self.is_wide else _NONE):
            return None
        return self._one_back(what, number)

    def _one_out(self, what: str, value: Any) -> float:
        kind = self.type
        if kind is float and type(value) in (int, float) and math.isfinite(value):
            return float(value)
        if kind is int and type(value) is int and abs(value) < _TOO_LARGE:
            return float(value)
        if kind is bool and type(value) is bool:
            return float(value)
        if issubclass(kind, Quantity) and type(value) is kind and math.isfinite(value._base):
            return float(value._base)
        if issubclass(kind, (Place, Thing)) and isinstance(value, kind):
            return float(value._n)
        raise TypeError(f"{what}: a {kind.__name__}, and not {value!r}")

    def _one_back(self, what: str, number: float) -> Any:
        kind = self.type
        if kind is float and math.isfinite(number):
            return number
        if issubclass(kind, Quantity) and math.isfinite(number):
            return kind.of_base(number)
        if number == number // 1 and abs(number) < _TOO_LARGE:
            whole = int(number)
            if kind is int:
                return whole
            if kind is bool and whole in (0, 1):
                return whole == 1
            if kind is Place and 0 <= whole < _MOST:
                return Place(whole)
            if issubclass(kind, Thing) and 0 <= whole < _MOST:
                if whole >= _MADE and kind in (Line, Thing) and core.position_count(whole) > 1:
                    return Line(whole)
                own = core.kind(whole)
                # The numbers of all kinds look the same.
                if own >= 0 and issubclass(made := _now.kinds[own], kind):
                    return made(whole)
        raise ValueError(f"{what} {number:g} for a {kind.__name__}, and that means nothing")


#: What runs on this thread, by the name of each measurement: `started`, and the `kinds` of the schema. And the first
#: `fault`, if there was one.
_now = threading.local()


def raise_fault() -> None:
    """Stop at the fault of a measurement, also if the rule caught it."""
    if wrong := vars(_now).pop("fault", None):
        raise wrong


class Asked:
    """The measurements that one rule can call, for a schema."""

    def __init__(self, schema: Schema, names: Iterable[str], rule: str, times: int) -> None:
        self._schema, self._names = schema, list(names)
        #: The id of the rule, and how many times the usual budget it may take.
        self._rule, self._times = rule, times
        self._started: dict[str, core.Started] = {}
        self._on: object = None
        for name in self._names:
            _module(schema, name)

    @contextmanager
    def here(self) -> Generator[None]:
        """A rule that runs in here asks these. They start anew for each map, and after each edit."""
        # The texts of a map have other numbers then, and a module looks them up when it starts.
        on = core.selected(), getattr(_opened, "edits", 0)
        if self._on != on:
            self.stop()
            self._start()
            self._on = on
        before = vars(_now).copy()
        vars(_now).clear()
        _now.started, _now.kinds = self._started, self._schema.kinds
        try:
            yield
        except BaseException:
            # One that stopped does not go on. Nor should whoever keeps the error keep it: only its own thread frees it.
            self.stop()
            raise
        finally:
            vars(_now).clear()
            vars(_now).update(before)

    def _start(self) -> None:
        each: dict[int, core.Started] = {}
        for name in self._names:
            module = _module(self._schema, name)
            try:
                self._started[name] = each.get(id(module)) or each.setdefault(
                    id(module), module.start(self._rule, self._times)
                )
            except ValueError as wrong:
                raise SchemaError(f"the module that measures {name} does not start: {wrong}") from None

    def stop(self) -> None:
        """Free their memory. The next judgement starts them again."""
        self._started, self._on = {}, None


def edited() -> None:
    """The map that is in use has changed."""
    _opened.edits = getattr(_opened, "edits", 0) + 1


def _module(schema: Schema, name: str) -> core.Measures:
    """The open module that has it. Each is opened once on a thread."""
    opened: dict[Any, core.Measures] = vars(_opened)
    key = (schema.layout, name)
    if key not in opened:
        edition = editions(schema, [name])[name]
        # Another one can be left from before, under another name.
        for file in sorted(schema.folder.glob("measures/*.wasm")):
            module = file.read_bytes()
            own, names = core.measures_in(module)
            if name in names and own == edition:
                try:
                    made = core.Measures(schema.layout, module)
                except ValueError as wrong:
                    raise SchemaError(f"{file}: {wrong}") from None
                opened.update({(schema.layout, one): made for one in names})
                break
        else:
            text = (
                f"no module in {schema.folder / 'measures'} measures {name} in the edition that the schema found there"
            )
            raise SchemaError(f"{text}. Build it, and load the schema again")
    return opened[key]


#: The modules that are open on this thread, by schema and name, and how many `edits` there were.
_opened = threading.local()


def editions(schema: Schema, names: Iterable[str]) -> dict[str, str]:
    """What stands for the module of each, as a rule says it."""
    declared = json.loads(schema.layout)["measures"]
    missing = [name for name in names if not declared[name]["edition"]]
    if missing:
        raise SchemaError(f"no module in {schema.folder / 'measures'} measures {missing[0]}. Build it first")
    return {name: declared[name]["edition"] for name in names}


def named_in(module: types.ModuleType, *, helpers: list[types.ModuleType] | None = None) -> list[str]:
    """Find imported measurements and optionally collect the local helper modules visited along the way."""
    folder = Path(module.__file__ or "").resolve().parent.parent
    found: set[str] = set()
    seen = {module.__name__}
    left = [module]
    while left:
        one = left.pop()
        for value in list(vars(one).values()):
            if isinstance(value, EngineWord):
                continue
            if isinstance(value, Measurement):
                found.add(value.name)
                continue
            other = value if isinstance(value, types.ModuleType) else sys.modules.get(getattr(value, "__module__", ""))
            if other is None or other.__name__ in seen:
                continue
            # A file with words can have the name too.
            if isinstance(vars(other).get("SCHEMA"), Schema) and Path(other.__file__ or "").stem == "kinds":
                if other is value:
                    # `import kinds`: it has all of them, and `kinds.sag` stands in the file.
                    used = {
                        node.attr
                        for node in ast.walk(ast.parse(inspect.getsource(one)))
                        if isinstance(node, ast.Attribute)
                    }
                    some = [
                        here
                        for here in vars(other).values()
                        if isinstance(here, Measurement) and not isinstance(here, EngineWord)
                    ]
                    found.update(here.name for here in some if here.name in used)
            elif Path(getattr(other, "__file__", None) or "/").resolve().is_relative_to(folder):
                seen.add(other.__name__)
                left.append(other)
                if helpers is not None:
                    helpers.append(other)
    return sorted(found)


__all__ = [
    "Asked",
    "Unknown",
    "edited",
    "editions",
    "engine_word",
    "incoming",
    "line_through",
    "measurement",
    "named_in",
    "near",
    "near_drawn",
    "near_if_covered",
    "raise_fault",
]
