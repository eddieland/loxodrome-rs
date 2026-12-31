"""How a schema says what there is: kinds of things, their properties and links.

A schema is written as `schema.toml`. `kinds.py` is printed from it, and this reads that:

    SCHEMA = Schema("playground", version=1)

    class Slide(Line):
        "A slide, drawn from its top to its foot."

        height: Length = value(unit="m")
        "From the ground to its top."

        ladders: Links[Ladder] = link()
        "Those that lead up to it."

A class is a kind. A property is an attribute with a type, and the text below it
says what it means. `| None` says that a thing may have none, which is something
else than not knowing it. What rules ask again and again is a function beside them: a word.
"""

from __future__ import annotations

import ast
import inspect
import itertools
import math
import re
import sys
import types
import typing
from collections.abc import Callable
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Literal, TypeAlias, TypeVar, Union, override

from loxodrome.rules import core
from loxodrome.rules.drawing import Geometry
from loxodrome.rules.errors import NEAREST, NoVerdict, SchemaError
from loxodrome.rules.measure import Ground, Place, _distance, area_holds
from loxodrome.rules.quantities import _LATER, Length, Quantity

_T = TypeVar("_T")

#: A tuple of zero or more links, exported as `loxodrome.rules.Links`.
#:
#: Forward lists keep written order and repeats. Reverse lists give each source
#: once, in ascending map ID byte order.
Links: TypeAlias = tuple[_T, ...]

_EMPTY = math.inf
#: Names in rows that are no kind.
_NO_KIND = ("units", "removed", "crs", "covers")


class _MapText(str):
    """Apply the compiled search limit when running examples in Python."""

    def _check_size(self, part: str) -> None:
        for value in (self, part):
            if len(value) > 4096 or len(value.encode("utf-8")) > 4096:
                raise NoVerdict("cannot_measure", "text over 4096 UTF-8 bytes")

    @override
    def __contains__(self, part: object, /) -> bool:
        if not isinstance(part, str):
            raise TypeError("compare two texts with 'part in text'")
        self._check_size(part)
        return super().__contains__(part)

    @override
    def startswith(self, prefix: str | tuple[str, ...], *args: Any) -> bool:
        if isinstance(prefix, str):
            self._check_size(prefix)
        return super().startswith(prefix, *args)

    @override
    def endswith(self, suffix: str | tuple[str, ...], *args: Any) -> bool:
        if isinstance(suffix, str):
            self._check_size(suffix)
        return super().endswith(suffix, *args)


class Property:
    """An attribute of a kind: a column of the data, and how a rule reads it."""

    def __init__(
        self,
        *,
        unit: str | None = None,
        links: bool = False,
        at_least: int = 0,
        reverse_of: Any = None,
    ) -> None:
        self.unit = unit
        self.links = links
        #: So many links it needs. With fewer, what they are is not known.
        self.at_least = at_least
        self.reverse_of: Property | None = reverse_of
        #: Name of the attribute, and the kind that has it.
        self.name = ""
        self.owner: type[Thing]
        #: Its number in the core, which knows no names.
        self.number = -1
        #: What it means, from the text below it.
        self.about = ""
        #: Names that it had before.
        self.required = False
        self.datum: str | None = None
        self.height_unit: str | None = None
        self.optional = False
        #: The one of them all, by its type: a kind of quantity, `float`, `int`,
        #: `bool`, `str`, or the kind that it links to.
        self.type: type = object
        #: A text that is one of these.
        self.choices: tuple[str, ...] | None = None
        #: Whether it has any number of links, and not one.
        self.several = False
        self._read: Callable[[Thing], Any] = self._too_early

    def __set_name__(self, owner: type[Thing], name: str) -> None:
        self.name = name
        self.owner = owner

    def __get__(self, thing: Thing | None, owner: type[Thing]) -> Any:
        return self if thing is None else self._read(thing)

    def __repr__(self) -> str:
        return f"{self.owner.__name__}.{self.name}"

    @property
    def column(self) -> str:
        """Kind and name as in the data."""
        return f"{self.owner.table}.{self.name}"

    def _too_early(self, thing: Thing) -> Any:
        raise SchemaError(f"{self!r} is read before its schema is complete")

    def missing(self, thing: Thing, reason: str = "missing_value") -> NoVerdict:
        """Nobody knows it: for this thing, or at all."""
        if not core.has_column(self.number) and self.reverse_of is None:
            return NoVerdict("not_in_data", self.column)
        return NoVerdict(reason, self.name if _judged.get() == thing._n else thing.id)

    def _number(self, thing: Thing) -> Any:
        count = core.number_of(thing._n, self.number)
        if count != count:
            raise self.missing(thing)
        return None if count == _EMPTY else self._make(count)

    def _text(self, thing: Thing) -> str | None:
        code = core.text_of(thing._n, self.number)
        if code == -1:
            raise self.missing(thing)
        return None if code == -2 else _MapText(core.text(code))

    def _several(self, thing: Thing) -> Links[Any]:
        count = core.link_count(thing._n, self.number)
        if count < self.at_least:
            raise self.missing(thing, "missing_link")
        return tuple(self._target(thing, at) for at in range(count))

    def _one(self, thing: Thing) -> Any:
        count = core.link_count(thing._n, self.number)
        if count < 0 or (count == 0 and not self.optional):
            raise self.missing(thing, "missing_link")
        return self._target(thing, 0) if count else None

    def _target(self, thing: Thing, at: int) -> Any:
        target = core.link_at(thing._n, self.number, at)
        kind = core.kind(target)
        if kind < 0 or not issubclass(self.owner.schema.kinds[kind], self.type):
            raise NoVerdict("missing_thing", core.id_of(target))
        return self.owner.schema.kinds[kind](target)

    def settle(self, annotation: Any, where: str) -> None:
        """Take what the type says."""
        parts = (
            typing.get_args(annotation) if typing.get_origin(annotation) in (Union, types.UnionType) else (annotation,)
        )
        self.optional = type(None) in parts
        parts = tuple(part for part in parts if part is not type(None))
        if len(parts) != 1:
            raise SchemaError(f"{where} has several types. One of them, or one and None")
        kind: Any
        one: Any = parts[0]
        if self.links or self.reverse_of:
            self.several = typing.get_origin(one) is tuple
            self.type = typing.get_args(one)[0] if self.several else one
            if not (isinstance(self.type, type) and issubclass(self.type, Thing)):
                raise SchemaError(f"{where} is a link, so its type is a kind, such as `Links[Swing]`")
            if self.several and self.optional:
                raise SchemaError(f"{where}: links may be none anyway, so leave out `| None`")
            self._read = self._several if self.several else self._one
            return
        if typing.get_origin(one) is Literal:
            self.choices = typing.get_args(one)
            if not all(isinstance(choice, str) for choice in self.choices):
                raise SchemaError(f"{where}: a Literal has texts only. Use an int for a number")
            one = str
        if not isinstance(one, type) or not (issubclass(one, (Quantity, Geometry)) or one in (float, int, bool, str)):
            raise SchemaError(f"{where}: a value is a quantity, a float, an int, a bool, a str or a Literal, not {one}")
        if one in _LATER:
            units = typing.cast(type[Quantity], one).units
            word = (self.unit if self.unit in units else list(units)[-1]).replace("/", "_per_")
            raise SchemaError(
                f"{where} holds {one.__name__}, which a column cannot do yet. "
                f'Record holds = "number" and write {word}({self.column}) in the rule'
            )
        self.type = one
        kind = typing.cast(Any, one)
        if issubclass(one, Geometry):

            def view(thing: Thing) -> Geometry | None:
                result = kind(thing._n, self.number)
                return None if result._n == -1 else result

            self._read = view
            return
        if issubclass(one, Quantity):
            if self.unit is None:
                raise SchemaError(f"{where} needs a unit: `= value(unit={next(iter(kind.units))!r})`")
            kind.factor(self.unit)
            self._make = kind.of_base
        elif self.unit is not None:
            raise SchemaError(
                f"{where} is a plain {one.__name__}, so it has no unit. Use a quantity, or one of your own"
            )
        else:
            self._make = one
        self._read = self._text if one is str else self._number

    _make: Callable[[float], Any]


def value(*, unit: str | None = None) -> Any:
    """A property with a value. `unit` is the one that people see. Data may come in any unit of its kind."""
    return Property(unit=unit)


def link(*, at_least: int = 0) -> Any:
    """A property that leads to other things: `Links[Swing]` to several, `Swing` to one.

    With fewer than `at_least`, a rule that reads them gives no verdict.
    """
    return Property(links=True, at_least=at_least)


def reverse(of: Any) -> Any:
    """The things that link here with another property. The data does not have it: it follows.

    If that property belongs to a class further down, write `reverse(lambda: Slide.ladders)`.
    """
    return Property(reverse_of=of)


#: Number of what is judged. A message names its property, and otherwise the
#: thing that lacks something.
_judged: ContextVar[int] = ContextVar("judged", default=-1)


class Thing:
    """A row of a generated kind, available during a judgement.

    The rule receives this object. The constructor takes an internal
    number. Use `id` for the map id and `draw` to make an example row.
    """

    schema: typing.ClassVar[Schema]
    #: Name of its kind in the data.
    table: typing.ClassVar[str] = ""
    shape: typing.ClassVar[str] = "none"

    __slots__ = ("_n",)

    def __init__(self, number: int) -> None:
        self._n = number

    def __init_subclass__(cls) -> None:
        if cls.__module__ != __name__:
            cls.table = _table(cls.__name__)

    @property
    def id(self) -> str:
        """Its id on the map."""
        return core.id_of(self._n)

    def knows(self, *properties: Any) -> bool:
        """Test whether all these properties are known without following forward lists.

        Pass properties on the kind, for example `frame.knows(Frame.posts)`.
        A supplied empty list is known. So is an explicit optional None.
        """
        for one in properties:
            if issubclass(one.type, Geometry):
                if core.drawing_state(self._n, one.number) < 0:
                    return False
                continue
            if one.several and one.reverse_of is None:
                if core.written(self._n, one.number) < 0:
                    return False
                continue
            try:
                one._read(self)
            except NoVerdict:
                return False
        return True

    def precedes(self, other: Thing) -> bool:
        """Test which end owns a symmetric pair using the engine's id order.

        Guard `emit` with this check to report a pair once.
        """
        return core.precedes(self._n, other._n) == 1

    def written(self, link: Any, /) -> int:
        """Count written forward links, including repeats and absent targets.

        Give the property on the kind. An omitted list raises NoVerdict.
        An explicit empty list returns zero.
        """
        count = core.written(self._n, link.number)
        if count < 0:
            raise link.missing(self, "missing_link")
        return count

    def links_to(self, link: Any, other: Thing, /) -> bool:
        """Whether the link names this thing, without reading any other target."""
        answer = core.links_to(self._n, link.number, other._n)
        if answer < 0:
            raise link.missing(self, "missing_link")
        return bool(answer)

    def name_in_finding(self) -> None:
        """Let a finding name this too. What is judged is always named."""
        core.name(self._n)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Thing) and self._n == other._n

    def __hash__(self) -> int:
        return hash(self._n)

    def __repr__(self) -> str:
        return f"{self.table} {self.id}"


def is_drawn(thing: Thing, /) -> bool:
    """Whether this thing is drawn. An omitted or null plan gives False without a gap."""
    return core.drawing_state(thing._n, -1) == 1


class _Located(Thing):
    def distance_to(self, other: Ground | Thing) -> Length:
        """Minimum plan distance to a place or a whole drawing. Areas include their interiors."""
        if isinstance(other, Ground):
            return other.distance_to(self)
        if not isinstance(other, Thing):
            raise TypeError("distance_to takes a place or a thing")
        return _distance(core.thing_distance(self._n, other._n))


class Point(_Located):
    """A map thing at one position. Obtain a Place by calling `place()`.

    This is the base of a generated kind. For a latitude and longitude
    in degrees outside a rule, use `loxodrome.Point`.
    """

    shape = "point"

    def place(self) -> Place:
        """Where it is."""
        return Place(core.place_on(self._n, 0))


class Line(_Located):
    """A thing with two positions or more, in the order in which they were drawn."""

    shape = "line"

    def start(self) -> Place:
        """First drawn position."""
        return Place(core.place_on(self._n, 0))

    def end(self) -> Place:
        """Last drawn position."""
        return Place(core.place_on(self._n, -1))

    def places(self) -> list[Place]:
        """Every drawn position."""
        return [Place(core.place_on(self._n, at)) for at in range(core.position_count(self._n))]

    def length(self) -> Length:
        """Along the line, seen from above."""
        return Length.of_base(core.line_length(self._n))

    def nearest(self, place: Place) -> Place:
        """Return the nearest Place on the line, including between vertices.

        Call `line.nearest(post.place())`. A Ground from a named geometry
        instead of a Place raises TypeError.
        """
        if not isinstance(place, Place):
            raise TypeError(NEAREST)
        found = core.line_nearest(self._n, place._n)
        if found < 0:
            raise NoVerdict("too_short", self)
        return Place(found)


class Area(_Located):
    """A thing with a border: three positions or more, the first of which closes it."""

    shape = "area"

    def places(self) -> list[Place]:
        """Its corners: every drawn position. The last one is joined to the first."""
        return [Place(core.place_on(self._n, at)) for at in range(core.position_count(self._n))]

    def holds(self, place: Place) -> bool:
        """Whether a place lies in it. Its border belongs to it."""
        return area_holds(self, place)

    def square_meters(self) -> float:
        """Its size in square meters, with the same even-odd interior as holds."""
        return core.area_size(self._n)


_BASES = (Thing, _Located, Point, Line, Area)


class Schema:
    """A schema: its name, its version, and which properties an exception may name.

    `limits_by` names properties, the outer one first. A rule can then set
    another limit for a value of them. A link is followed as long as it leads
    on to its own kind, such as from a corner to its playground.
    """

    def __init__(self, name: str, *, version: int, limits_by: tuple[str, ...] = ()) -> None:
        self.name = name
        self.version = version
        self.limits_by = limits_by
        #: Each kind that has a table, by its number in the core.
        self.kinds: list[type[Thing]] = []
        #: Every property, by its number in the core.
        self.properties: list[Property] = []
        self.all_kinds: list[type[Thing]] = []
        #: The module, for its words and texts.
        self.module: types.ModuleType
        #: Where its files are, such as the modules in `measures/`.
        self.folder = Path()
        #: The schema as the core reads it.
        self.layout = ""

    def complete(self, module: types.ModuleType) -> Schema:
        """Take the kinds of the module, and check them. Called once by `load`."""
        self.module = module
        named = [kind for kind in vars(module).values() if _is_kind(kind)]
        # Bases that stand in another file of the user are kinds as well.
        above = [base for kind in named for base in reversed(kind.__mro__) if _is_kind(base)]
        self.all_kinds = list(dict.fromkeys([*named, *above]))
        texts = {}
        for name in {kind.__module__ for kind in self.all_kinds}:
            texts.update(_texts(sys.modules[name]))
        for kind in self.all_kinds:
            if kind.table in _NO_KIND:
                raise SchemaError(f"{kind.__name__}: this name is taken. Choose another")
            kind.schema = self
            if not kind.__doc__:
                raise SchemaError(f"{kind.__name__} does not say what it is: write a text below its name")
            try:
                hints = typing.get_type_hints(kind)
            except (NameError, AttributeError, TypeError) as wrong:
                raise SchemaError(f"a type in {kind.__name__}: {wrong}") from None
            for name, one in vars(kind).items():
                if isinstance(one, Property):
                    where = f"{kind.__name__}.{name}"
                    if name not in hints:
                        raise SchemaError(f"{where} has no type")
                    if one.reverse_of is not None and not isinstance(one.reverse_of, Property):
                        one.reverse_of = one.reverse_of()
                    one.about = texts.get((kind.__name__, name), "")
                    if not one.about:
                        raise SchemaError(f"{where} does not say what it means: write a text below it")
                    if any(hasattr(base, name) for base in _BASES if issubclass(kind, base)):
                        raise SchemaError(f"{where}: this name is taken. Choose another")
                    for base in kind.__mro__[1:]:
                        if isinstance(vars(base).get(name), Property):
                            raise SchemaError(f"{where}: {base.__name__} has it already, and {kind.__name__} with it")
                    one.settle(hints[name], where)
                    one.number = len(self.properties)
                    self.properties.append(one)
        parents = {base for kind in self.all_kinds for base in kind.__mro__[1:]}
        self.kinds = [kind for kind in self.all_kinds if kind not in parents]
        for one in self.properties:
            if one.reverse_of and not (one.reverse_of.links and issubclass(one.owner, one.reverse_of.type)):
                raise SchemaError(
                    f"{one!r} turns {one.reverse_of!r} around, which does not lead to a {one.owner.__name__}"
                )
        for name in self.limits_by:
            some = [one for one in self.properties if one.name == name]
            if not some:
                raise SchemaError(f"limits_by: no kind has a property {name}")
            if not all(one.type is bool for one in some) and not all(
                one.type is str or (one.links and not one.several) for one in some
            ):
                raise SchemaError(f"limits_by: {name} must be a flag, text or single link on every kind that has it")
        return self

    def below(self, kind: type[Thing]) -> list[int]:
        """List table numbers for a kind and its concrete subclasses.

        A kind outside this schema raises SchemaError.
        """
        found = [number for number, one in enumerate(self.kinds) if issubclass(one, kind)]
        if not found:
            raise SchemaError(f"{kind.__name__} is not a kind of the schema {self.name}")
        return found

    def of(self, kind: type[Thing]) -> list[Property]:
        """All properties of a kind, those of its bases first."""
        return [one for one in self.properties if issubclass(kind, one.owner)]

    def property(self, kind: type[Thing], name: str) -> Property:
        """Look up a property on a kind by data name. An unknown name raises SchemaError."""
        for one in self.of(kind):
            if name == one.name:
                return one
        known = ", ".join(one.name for one in self.of(kind) if not one.reverse_of)
        raise SchemaError(f"{kind.table} has no property {name!r}. It has: {known}")


def _table(name: str) -> str:
    """Name of a kind in the data: `rope_net` for `RopeNet`."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def _is_kind(one: object) -> bool:
    return isinstance(one, type) and issubclass(one, Thing) and one not in _BASES


def _texts(module: types.ModuleType) -> dict[tuple[str, str], str]:
    """The text below each attribute, which Python itself throws away."""
    found = {}
    for kind in ast.parse(inspect.getsource(module)).body:
        if isinstance(kind, ast.ClassDef):
            for one, below in itertools.pairwise(kind.body):
                if isinstance(one, ast.AnnAssign) and isinstance(one.target, ast.Name):
                    if isinstance(below, ast.Expr) and isinstance(below.value, ast.Constant):
                        found[kind.name, one.target.id] = inspect.cleandoc(str(below.value.value))
    return found


def schema_of(module: types.ModuleType) -> Schema:
    """The schema of a module, complete and checked."""
    schema = getattr(module, "SCHEMA", None)
    if not isinstance(schema, Schema):
        raise SchemaError(f'{module.__name__} has no `SCHEMA = Schema("…", version=1)`')
    return schema if schema.kinds else schema.complete(module)
