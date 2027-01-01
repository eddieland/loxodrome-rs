"""Read plain rule signatures and check every use before loading trusted examples."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any, NoReturn

from loxodrome.rules import core, quantities
from loxodrome.rules.errors import SchemaError


class Refused(SchemaError):
    """A source error with the line of the offending expression."""


@dataclass(frozen=True)
class Kind:
    """One kind of limit, with its sign, its word and the sign when the limit stands on the left."""

    sign: type[ast.cmpop]
    word: str
    mirror: type[ast.cmpop]


KINDS = {
    "AtMost": Kind(ast.LtE, "at_most", ast.GtE),
    "AtLeast": Kind(ast.GtE, "at_least", ast.LtE),
    "Below": Kind(ast.Lt, "below", ast.Gt),
    "Above": Kind(ast.Gt, "above", ast.Lt),
}
WORDS = [kind.word for kind in KINDS.values()]
SIGNS: dict[type[ast.cmpop], str] = {
    ast.LtE: "<=",
    ast.GtE: ">=",
    ast.Lt: "<",
    ast.Gt: ">",
    ast.Eq: "==",
    ast.NotEq: "!=",
}
ANSWERS = ("check", "Pass", "Fail", "Skip", "Gap", "Done")
UNITS = {word: unit for word, unit in vars(quantities).items() if isinstance(unit, quantities.Unit)}


@dataclass(frozen=True)
class Amount:
    """Keep the written number intact until the settings reader checks its token."""

    word: str
    count: int | float
    unit: str

    def ratio(self) -> tuple[int, int]:
        """Reduce the written decimal step, avoiding the binary expansion of a float."""
        return Decimal(str(self.count)).as_integer_ratio()

    def __str__(self) -> str:
        if self.word in UNITS:
            return f"{self.word}({self.count})"
        return f'{self.word}({self.count}, "{self.unit}")'


@dataclass
class Number:
    """One declared limit or setting."""

    kind: str | None
    of: str
    value: Any
    arg: ast.arg
    default: ast.Call
    exact: bool = False
    round_to: Amount | None = None
    range: tuple[Any, Any] | None = None
    why: str | None = None
    pair_distance: bool = False


IN_ORDER = "pass each helper argument once in order, without its name, and give the helper no defaults"


def no(node: ast.expr | ast.stmt | ast.arg, text: str) -> NoReturn:
    """Refuse at this line."""
    raise Refused(f"line {node.lineno}: {text}")


def name(node: ast.AST | None) -> str | None:
    """The name, if it is just one."""
    return node.id if isinstance(node, ast.Name) else None


def is_read(node: ast.AST) -> bool:
    """Whether it is a name that is read, not one that is bound here."""
    return isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)


def is_call(node: ast.AST | None, *words: str) -> bool:
    """Whether it calls one of these."""
    return isinstance(node, ast.Call) and name(node.func) in words


def base(value: Any) -> Any:
    """A number to compare with others of its kind."""
    return value.count if isinstance(value, Amount) else value


@dataclass
class Literals:
    """Read settings from tokens. Legacy decorators allow only mm on named lengths."""

    file: Path
    lines: list[bytes]
    locations: dict[str, int] = field(default_factory=dict)
    millimetres: set[str] | None = None
    decimals: list[ast.Constant] = field(default_factory=list)
    steps: set[ast.expr] = field(default_factory=set)
    #: The number that is read, as its author can write it.
    such: str = "mm(…)"

    def refused(self, line: int) -> SchemaError:
        """The repair for a computed value on a legacy decorator."""
        return SchemaError(
            f"{self.file}:{line}: write the literal value here "
            f"or use a shared number in {self.file.with_suffix('.toml')}"
        )

    def check_decimals(self) -> None:
        """Check the token too, once we know the count or unit fits. The AST may have lost a fraction."""
        for node in self.decimals:
            digits = self.lines[node.lineno - 1][node.col_offset : node.end_col_offset].decode("ascii")
            value = node.value
            assert isinstance(value, float)
            try:
                if node in self.steps and Decimal(digits) == Decimal(str(value)):
                    continue
                if abs(value) < 2**53 and value.is_integer() and Decimal(digits) == int(value):
                    continue
            except InvalidOperation:
                pass
            if node in self.steps:
                raise SchemaError(f"{self.file}:{node.lineno}: give an exact decimal step, {digits} loses precision")
            raise SchemaError(
                f"{self.file}:{node.lineno}: got {digits}. Give a whole number or a quantity "
                "in whole units with magnitude below 2^53"
            )

    def __call__(self, node: ast.expr, key: str = "", path: str = "") -> Any:
        """Read a value without evaluating author code."""
        if path:
            self.locations[path] = node.lineno
        match node:
            case ast.UnaryOp(ast.USub(), ast.Constant(int() | float() as value) as arg) if type(value) is not bool:
                return -self(arg, key)
            case ast.Constant(float() as value):
                self.decimals.append(node)
                return value
            case ast.Constant(str() | int() as value):
                return value
            case ast.Tuple(items) | ast.List(items):
                parts = [self(item, key, f"{path}[{i}]") for i, item in enumerate(items)]
                return tuple(parts) if isinstance(node, ast.Tuple) else parts
            case ast.Dict(keys, values):
                pairs = {}
                for token, value_node in zip(keys, values):
                    if token is None:
                        raise self.refused(value_node.lineno)
                    name = self(token)
                    if not isinstance(name, str) or name in pairs:
                        raise SchemaError(f"{self.file}:{token.lineno}: use distinct literal string keys")
                    self.locations.setdefault(name, token.lineno)
                    limit = name if path.endswith(".limits") or self.millimetres is not None else ""
                    pairs[name] = self(value_node, limit, f"{path}[{name!r}]")
                return pairs
            case ast.Call(ast.Name(word), [arg], []) if key and word in UNITS:
                if self.millimetres is None or (word == "mm" and key in self.millimetres):
                    return self._amount(node, word, arg, UNITS[word].symbol, key)
            case ast.BinOp(arg, ast.Mult(), ast.Name(word)) if key and word in UNITS and self.millimetres is None:
                return self._amount(node, word, arg, UNITS[word].symbol, key)
            case ast.Call(ast.Name(word), [arg, ast.Constant(str() as unit)], []) if key and self.millimetres is None:
                return self._amount(node, word, arg, unit, key)
        if self.millimetres is not None or path:
            raise self.refused(node.lineno)
        if isinstance(node, ast.Call):
            no(
                node,
                f"{key}: write the number itself instead of {ast.unparse(node)}, such as {self.such}",
            )
        no(
            node,
            f"{key}: write a literal here, one number such as {self.such} or one text for why, instead of "
            f"{ast.unparse(node)}. The build reads it without running the file",
        )

    def _amount(self, node: ast.expr, word: str, arg: ast.expr, unit: str, key: str) -> Amount:
        if word in ("pct", "mm_per_m", "Slope") and isinstance(arg, ast.BinOp):
            no(arg, f"For a grade, write slope(fall, run). For a limit write one number, such as {self.such}")
        count = self(arg, key)
        if type(count) not in (int, float):
            raise self.refused(node.lineno)
        return Amount(word, count, unit)


class Own(str):
    """The name of a quantity that the schema declares."""

    file: Path
    source: ast.ImportFrom
    called: str

    def units(self) -> dict[str, float]:
        """Its units in the generated file, read without running it. Empty if it is not there."""
        parts = (self.source.module or "").split(".") if self.source.module else []
        above = [Path(), *self.file.absolute().parents]
        if self.source.level:
            above = [self.file.absolute().parents[self.source.level - 1]]
        for root in above:
            kinds = root.joinpath(*parts).with_suffix(".py") if parts else root / "__init__.py"
            if not kinds.is_file():
                continue
            try:
                body = ast.parse(kinds.read_bytes()).body
            except SyntaxError:
                return {}
            for one in body:
                if isinstance(one, ast.ClassDef) and one.name == self.called:
                    for line in one.body:
                        if isinstance(line, ast.Assign) and name(line.targets[0]) == "units":
                            return dict(ast.literal_eval(line.value))
            # The schema takes over a quantity of the library.
            return units_of(self.called)
        return {}


def units_of(of: str | None) -> dict[str, float]:
    """The units that a limit of this quantity can have. Empty for a count or for what is not known."""
    if isinstance(of, Own):
        return of.units()
    # A limit on a height is a length above the datum.
    kinds = {one.__name__: one for one in quantities._BUILTINS}
    kind = kinds.get("Length" if of == "Height" else str(of))
    return dict(kind.units) if kind else {}


def unit_of(key: str, of: str | None) -> str | None:
    """The unit that the name of a number ends in."""
    units = units_of(of)
    fitting = [unit for unit in units if key.endswith(suffix(unit))]
    if fitting:
        return max(fitting, key=len)
    if units:
        return None
    # Only the schema knows how it writes this unit.
    end = re.search(r"[^_]+(_per_[^_]+)?$", key)
    return end[0].replace("_per_", "/") if end else key


def spelled(key: str, of: str | None, value: object = "…") -> str:
    """A number of this limit as the author writes it, in the unit that its name ends in."""
    if of in ("int", None):
        return str(value)
    return written(of, unit_of(key, of) or "…", value)


def written(of: str | None, unit: str, value: object) -> str:
    """A number with this unit. Only some units of the library have a word of their own."""
    of = "Length" if of == "Height" else of
    word = unit.replace("/", "_per_")
    if not isinstance(of, Own) and word in UNITS and UNITS[word].kind.__name__ == of:
        return f"{word}({value})"
    return f'{of}({value}, "{unit}")'


def converted(key: str, of: str | None, value: Any) -> str:
    """The same amount in the unit of the name, or an open place if that is no whole number."""
    count: object = base(value) if isinstance(value, int | float | Amount) else "…"
    if isinstance(value, Amount):
        units, unit = units_of(of), unit_of(key, of)
        if value.unit in units and unit in units:
            exact = Fraction(str(value.count)) * Fraction(units[value.unit]) / Fraction(units[unit])
            count = exact.numerator if exact.denominator == 1 else "…"
        elif value.unit != unit:
            count = "…"
    return spelled(key, of, count)


def default(key: str, kind: str | None, of: str | None, value: object = "…", why: str = "…", ends: str = "") -> str:
    """The whole default of a limit or setting, ready to be copied."""
    step = f", round_to={spelled(key, of, 1)}" if kind and of != "int" else ""
    return f'{"limit" if kind else "setting"}({spelled(key, of, value)}{step}{ends}, why="{why}")'


def bare(node: ast.expr) -> str:
    """The digits of a written number, with or without its unit."""
    return ast.unparse(node.args[0] if isinstance(node, ast.Call) and node.args else node)


def limit_type(hint: ast.expr | None) -> tuple[str | None, str | None]:
    """The kind of a limit and what it holds, or None and a plain type."""
    match hint:
        case ast.Subscript(ast.Name(kind), ast.Name(of)) if kind in KINDS:
            return kind, of
    return None, name(hint)


def without_none(hint: ast.expr | None) -> ast.expr | None:
    """The type beside None in `Post | None` or `Optional[Post]`, or None if there is no such type."""
    match hint:
        case ast.BinOp(one, ast.BitOr(), ast.Constant(None)) | ast.BinOp(ast.Constant(None), ast.BitOr(), one):
            return one
        case ast.Subscript(ast.Name("Optional"), one):
            return one
    return None


def check_subject(arg: ast.arg, own: dict[str, Own]) -> None:
    """Refuse a subject that is not given as one kind."""
    key, hint = arg.arg, arg.annotation
    if name(hint):
        return
    if hint is None:
        no(arg, f"{key} has no type. Write the kind that the rule judges, such as chute: Chute")
    one, why = without_none(hint), "is never None, because the rule runs only for what is there"
    match hint:
        case ast.Subscript(ast.Name("list" | "tuple" | "set" | "Links" | "Sequence" | "Iterable"), one):
            why = "is a list, and a rule judges one thing at a time"
    if of := name(one):
        if of in ("Place", "Height", "int", "float", "bool", "str") or units_of(own.get(of, of)):
            no(arg, f"loxodrome does not fill in {key}. Measure it in the rule")
        no(arg, f"{key} {why}. Write {key}: {of}")
    no(arg, "give each subject its kind directly, such as chute: Chute")


def quantity_in(call: ast.Call) -> str:
    """The quantity of a limit that has no type, as its number or step says. A bare number is a count."""
    for value in (*call.args[:1], *(option.value for option in call.keywords if option.arg == "round_to")):
        word = name(value.func if isinstance(value, ast.Call) else getattr(value, "right", None))
        if word:
            return UNITS[word].kind.__name__ if word in UNITS else word
    return "int"


def read_number(
    arg: ast.arg, value: ast.expr | None, beside: bool | None, literal: Literals, own: dict[str, Own]
) -> Number | None:
    """Read one parameter of the rule. None for a thing of the map."""
    key = arg.arg
    if isinstance(arg.annotation, ast.Constant) and isinstance(arg.annotation.value, str):
        no(arg, f"{key}: write its type without quotes: {key}: {arg.annotation.value}")
    hint, inner = arg.annotation, without_none(arg.annotation)
    if limit_type(inner)[0] or (value is None and name(inner)):
        hint = inner
    kind, of = limit_type(hint)
    of = own.get(of, of) if of else of
    want = "limit" if kind else "setting"
    literal.such = spelled(key, of, 5 if of in ("int", None) else "…")
    if value is None and not kind and of in ("Length", "int"):
        ending = key if of == "int" or unit_of(key, of) else f"{key}_mm"
        no(
            arg,
            f"loxodrome does not fill in {key}. Measure it in the rule. "
            f"For a fixed number write {ending}: {of} = {default(ending, None, of)}",
        )
    if (kind or value is not None) and units_of(of) and not unit_of(key, of):
        ends = ", ".join(suffix(unit) for unit in units_of(of))
        no(arg, f"{key} is a {of}, so its name has to end in the unit that reports show, one of {ends}")
    if value is None:
        if hint and kind:
            no(arg, f"{key} has no number. Write {key}: {ast.unparse(hint)} = {default(key, kind, of)}")
        return None
    if hint and hint is not arg.annotation:
        no(arg, f"{key} is a limit, and a limit is never None. Write {key}: {ast.unparse(hint)}")
    written = ast.unparse(arg.annotation) if arg.annotation else "no type"
    if isinstance(arg.annotation, ast.Subscript) and not kind or isinstance(arg.annotation, ast.Call):
        word = name(arg.annotation.value if isinstance(arg.annotation, ast.Subscript) else arg.annotation.func)
        if word == "Band":
            no(
                arg,
                "only the old form has a Band. Put this file back as it was before the rewrite and leave it",
            )
        if word in KINDS:
            no(arg, f"{key}: {written} is no type. Write {key}: {word}[Length], or the quantity it has, or {word}[int]")
        no(
            arg,
            f"{key}: {written} is no type for a number. A setting has a plain type, such as {key}: Length = setting(…)",
        )
    if not isinstance(value, ast.Call) or name(value.func) not in ("limit", "setting"):
        no(arg, f"{key}: write its default as {default(key, kind, of)}")
    if name(value.func) != want:
        if kind:
            no(arg, f"{key} is a limit, so write {default(key, kind, of)}")
        if not of:
            no(
                arg,
                f"{key} is a limit without a type. Write {key}: AtMost[{quantity_in(value)}], "
                "or AtLeast, Below or Above if check(…) compares so",
            )
        no(
            arg,
            f"{key} is a plain {of}. If check(…) compares with it, its type is AtMost[{of}], AtLeast[{of}], "
            f"Below[{of}] or Above[{of}]. If the rule only uses it, write {default(key, None, of)}, without "
            f"round_to or exact",
        )
    if not of or len(value.args) > 1:
        no(arg, f"{key}: give one literal number and its type")
    given: dict[str, Any] = {}
    for option in value.keywords:
        if option.arg == "value":
            no(
                option.value,
                f"{key}: the number comes first, without value=. Write {default(key, kind, of, bare(option.value))}",
            )
        if option.arg not in ("exact", "round_to", "range", "why"):
            no(option.value, f"{key}: {want}(…) has no option {option.arg}. Write {default(key, kind, of)}")
        if option.arg in given:
            no(option.value, f"{key}: write {option.arg} once")
        given[option.arg] = literal(option.value, key)
        if option.arg == "round_to" and isinstance(option.value, ast.Call) and option.value.args:
            literal.steps.add(option.value.args[0])
        elif option.arg == "round_to" and isinstance(option.value, ast.BinOp):  # 0.5 * mm
            literal.steps.add(option.value.left)
    call, value = value, literal(value.args[0], key) if value.args else None
    number = Number(kind, of, value, arg, call, **given)
    if not call.args:
        if not beside:
            no(
                arg,
                f"{key} has no number, here or in a .toml file. Take number and why "
                f"from the old rule or its file in version control and write {default(key, kind, of)}",
            )
        if given.keys() & {"range", "why"}:
            no(
                arg,
                f"{key}: its number is in the .toml file, so its range and why belong there too. Leave them out here",
            )
    else:
        check_number(arg, number, beside)
    if not kind or of == "int":
        if given.keys() & {"exact", "round_to"}:
            no(arg, f"{key}: only a limit on a quantity takes exact or round_to")
    elif ("exact" in given) == ("round_to" in given) or ("exact" in given and number.exact is not True):
        no(
            arg,
            f"{key}: say how it compares: round_to={spelled(key, of, 1)} as an old limit without exact does, "
            "or exact=True if the old one had it, for the full reading. "
            "Only with round_to drop a .rounded(…) to the same step",
        )
    elif "round_to" in given:
        if not isinstance(number.round_to, Amount) or number.round_to.count <= 0:
            no(arg, f"{key}: round_to takes a step with a unit, such as {spelled(key, of, 1)}")
        step = number.round_to
        if not matches(key, number, step):
            no(
                arg,
                f"{key}: round_to must use the quantity and unit of the limit. "
                f"Write round_to={spelled(key, of, 1)}, as the old rule rounds",
            )
        if step.count >= 2**53 or max(step.ratio()) >= 2**53:
            no(arg, f"{key}: give a rounding step with numerator and denominator below 2^53")
        # Settings are whole, so a reduced step divides them exactly when its numerator does.
        for one in [value, *(number.range or ())]:
            if one is not None and base(one) % step.ratio()[0]:
                no(arg, f"{key}: {one} is no multiple of its step {step}, so the rounded reading could never equal it")
    return number


def suffix(unit: str) -> str:
    """Use the same name as a profile or report, including compound units."""
    return "_" + unit.replace("/", "_per_").lower()


def matches(key: str, number: Number, value: Any) -> bool:
    """Does the value have the declared type and the unit shown in reports?"""
    if number.of == "int":
        return type(value) is int
    if not isinstance(value, Amount):
        return False
    of = UNITS[value.word].kind.__name__ if value.word in UNITS else value.word
    same = number.of == of or (number.kind is not None and number.of == "Height" and of == "Length")
    return same and key.endswith(suffix(value.unit))


def check_number(arg: ast.arg, number: Number, beside: bool | None) -> None:
    """Refuse a number, range or reason that cannot be meant."""
    key, value, ends = arg.arg, number.value, number.range
    if beside is not None:
        no(
            arg,
            f"{key} has a number here, and there is a .toml file beside the rule. "
            'Keep one. Either move all of the file here and delete it, an except as exceptions=[When({"age_group": '
            '"toddlers"}, limits={"max_gap_mm": mm(200)})] on @rule. Or write '
            f"limit({'' if number.of == 'int' else f'round_to={spelled(key, number.of, 1)}'}) and leave number, range"
            " and why to the file",
        )
    if not isinstance(value, Amount | int | float) or isinstance(value, bool):
        no(arg, f"{key}: {value!r} is no number")
    if number.of == "int":
        if isinstance(value, Amount):
            no(arg, f"{key} is a count, so {value} does not fit. Write a bare number")
        if not isinstance(value, int):
            no(arg, f"{key} is a count, so write a whole number")
    elif not isinstance(value, Amount):
        no(arg, f"{key} is a {number.of}, so give the number its unit: {spelled(key, number.of, value)}")
    elif not key.endswith(suffix(unit := value.unit)):
        no(
            arg,
            f"{key} is given in {unit}. Write it in the unit of its name, {converted(key, number.of, value)}, "
            f"because reports show the bare number. Another unit rounds differently and "
            f"needs a name ending in {suffix(unit)}",
        )
    elif not matches(key, number, value):
        no(arg, f"{key}: give a {number.of} in the unit of its name")
    if not isinstance(number.why, str) or not number.why.strip():
        no(arg, f'{key} has no reason. Add why="…"')
    if ends is None:
        return
    if not isinstance(ends, tuple) or len(ends) != 2:
        no(
            arg,
            f"{key}: write range=({spelled(key, number.of)}, {spelled(key, number.of)}) "
            "in round brackets, the lowest and the highest",
        )
    if any(not matches(key, number, one) for one in ends):
        both = ", ".join(converted(key, number.of, one) for one in ends)
        no(arg, f"{key}: write its range like its number: range=({both})")
    if base(ends[0]) > base(ends[1]):
        no(arg, f"{key}: its range runs backwards")
    if not base(ends[0]) <= base(value) <= base(ends[1]):
        no(arg, f"{key}: {value} lies outside its own range")


def read_numbers(
    judge: ast.FunctionDef, beside: bool | None, literal: Literals, own: dict[str, Own]
) -> dict[str, Number]:
    """All limits and settings of the rule, in the order of its signature."""
    if judge.args.kwonlyargs or judge.args.posonlyargs or judge.args.vararg or judge.args.kwarg:
        no(judge, "write the subjects and numbers as ordinary parameters")
    args, defaults = judge.args.args, judge.args.defaults
    padded = [None] * (len(args) - len(defaults)) + defaults
    found = {arg.arg: read_number(arg, default, beside, literal, own) for arg, default in zip(args, padded)}
    return {key: number for key, number in found.items() if number}


def check_changes(changes: Any, numbers: dict[str, Number], where: str) -> None:
    """Check the literal replacements on a When against the signature."""
    if not isinstance(changes, dict):
        raise SchemaError(f"{where}: write the exception limits as a dictionary")
    for key, value in changes.items():
        number = numbers.get(key)
        if not number or not number.kind:
            raise SchemaError(f"{where}: an exception names {key}, and the rule declares no such limit")
        why = f"{where}: the exception for {key}"
        if not matches(key, number, value):
            raise SchemaError(f"{why} needs a number like the limit's own: {converted(key, number.of, value)}")
        if number.round_to and base(value) % number.round_to.ratio()[0]:
            raise SchemaError(f"{why}: {value} is no multiple of its step {number.round_to}")
        if number.range and not base(number.range[0]) <= base(value) <= base(number.range[1]):
            raise SchemaError(f"{why}: {value} lies outside its range")


def ends_with_answer(body: list[ast.stmt]) -> bool:
    """Whether each path through it returns or raises. A loop may not run, so it does not count."""
    match body[-1]:
        case ast.Return() | ast.Raise():
            return True
        case ast.If(_, then, other) if other:
            return ends_with_answer(then) and ends_with_answer(other)
    return False


class Checker:
    """Look at every use of a limit and at every answer."""

    def __init__(
        self, tree: ast.Module, judge: ast.FunctionDef, numbers: dict[str, Number], own: Iterable[str] = ()
    ) -> None:
        self.judge, self.numbers = judge, numbers
        self.helpers = {one.name: one for one in tree.body if isinstance(one, ast.FunctionDef) and one is not judge}
        # Index parents once. Examples can be longer than the rule itself.
        self.up = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        #: What the author wrote or imported. It can have the name of a word of the old form.
        self.own = {*own, *self.helpers}
        self.returns: list[ast.Return] = []
        self.limits = {key: key for key, one in numbers.items() if one.kind}
        self.pair: set[str] = set()
        self.used: set[str] = set()
        self.unnumbered: ast.Call | None = None
        self.scopes: dict[str, dict[str, str]] = {}

    def run(self) -> None:
        """Start at the rule. Helpers follow from the calls that hand them a limit."""
        # A call can discard an answer even inside a helper that returns an
        # ordinary value. Check placement before following the returned calls.
        answering = {
            word
            for word, helper in self.helpers.items()
            if name(helper.returns) in ("Result", "Checked", *ANSWERS)
            or any(isinstance(part, ast.Return) and is_call(part.value, *ANSWERS) for part in ast.walk(helper))
        }
        for node in self.up:
            if isinstance(node, ast.Call) and name(node.func) in answering:
                self.placement(node)
        self.visit(self.judge, self.limits)
        for key, number in self.numbers.items():
            if key not in self.used:
                no(
                    self.judge,
                    f"{key} is declared and never checked. Write return {self.form()}"
                    if number.kind
                    else f"{key} is declared and never used",
                )

    def form(self, at: str = "") -> str:
        """The check that this rule needs."""
        readings = [f"reading {SIGNS[KINDS[one.kind].sign]} {key}" for key, one in self.numbers.items() if one.kind]
        return f"check({', '.join(readings)}{at})" if readings else 'Pass() or Fail("reason")'

    def nothing(self) -> str:
        """What a path without a comparison returns."""
        emits = any(is_call(node, "emit") for node in ast.walk(self.judge))
        return "return Done()" if emits else 'return Skip("why there is nothing to compare")'

    def reached(self) -> list[ast.FunctionDef]:
        """The rule and the helpers of this file that it uses, also through one another."""
        found = [self.judge]
        for function in found:
            names = [node for node in ast.walk(function) if isinstance(node, ast.Name | ast.arg)]
            local = {one.arg if isinstance(one, ast.arg) else one.id for one in names if not is_read(one)}
            used = {one.id for one in names if isinstance(one, ast.Name)} - local
            found += [one for word, one in self.helpers.items() if word in used and one not in found]
        return found

    def leftovers(self) -> None:
        """Name the new word for each one of the old form, at its own line.

        The file can still hold helpers that only old rules import. Those stay as they are.
        """
        chains = {
            "at": "Write the pin inside: {form}",
            "show": "Write each place by its name inside: check(…, near=place)",
            "lower_bound": "Write check(…, could_grow=Gap(reason, thing))",
        }
        old = "Only the old form can say it. Put this file back as it was before the rewrite and leave it"
        calls = [node for one in self.reached() for node in ast.walk(one) if isinstance(node, ast.Call)]
        for node in sorted(calls, key=lambda n: (n.lineno, n.col_offset)):
            word, called = name(node.func), node.func
            if word in self.own:
                continue
            if isinstance(called, ast.Attribute):
                inner: ast.expr = called.value
                while isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute):
                    inner = inner.func.value
                first = inner.func if isinstance(inner, ast.Call) else inner
                if name(first) in self.own:
                    continue
                if is_call(inner, "check", "Measured") and called.attr in ("so_far", "upper_bound"):
                    no(node, f".{called.attr}(…) has no place in a plain check. {old}")
                if is_call(inner, "check") and called.attr in chains:
                    no(
                        node,
                        f"check(…) has no .{called.attr}(…). "
                        + chains[called.attr].format(form=self.form(", at=place")),
                    )
                if name(inner) == "Measured" and called.attr == "nothing":
                    no(node, f"Measured belongs to the old form. Here write {self.nothing()}")
            if word == "Measured":
                up = self.up[node]
                bound = isinstance(up, ast.Attribute) and up.attr
                if bound not in ("so_far", "upper_bound"):
                    more = " A helper takes the limit as a parameter of that type" if self.numbers else ""
                    no(node, f"Measured(…) belongs to the old form. Write {self.form(', at=place')}.{more}")
            if word == "also":
                no(node, f"also(…) belongs to the old form. Give one check all readings: {self.form()}")
            if (
                word == "setting"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and type(node.args[0].value) is str
            ):
                key = node.args[0].value
                of = name(node.args[1]) if len(node.args) > 1 else "int"
                declared = "" if key in self.numbers else f": {key}: {of} = {default(key, None, of)}"
                no(node, f"write {key} itself. It is a parameter of the rule now{declared}")

    def visit(self, function: ast.FunctionDef, limits: dict[str, str]) -> None:
        """Check one function."""
        before = self.scopes.get(function.name)
        if before is not None:
            if before != limits:
                no(function, f"{function.name} gets different limits from two calls. Use a separate helper for each")
            return
        self.scopes[function.name] = limits
        nodes = [node for one in function.body for node in ast.walk(one)]
        emits = any(is_call(node, "emit") for node in nodes)
        if emits and function is not self.judge:
            no(
                function,
                f"emit(…) has to stand in the rule itself. Write emit(other, lambda: {function.name}(…)) there "
                "and return one check(…) here",
            )
        for node in nodes:
            if isinstance(node, ast.Return):
                self.answer(node, emits)
                if node.value is not None:
                    self.returns.append(node)
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                no(node, "write the helper beside the rule")
            if isinstance(node, ast.arg) and node.arg in (limits.keys() | self.numbers.keys()):
                no(node, f"{node.arg} is declared in the signature. Use another name here")
            if isinstance(node, ast.Name):
                self.name(node, limits)
            elif isinstance(node, ast.Call):
                self.call(node, limits)
        if not ends_with_answer(function.body):
            no(function.body[-1], f"the rule can end here without an answer. Add {self.nothing()}")

    def name(self, node: ast.Name, limits: dict[str, str]) -> None:
        """Check one use of a name that may be a limit."""
        key = node.id
        if key not in limits and (limits is not self.limits or key not in self.numbers):
            return
        if not isinstance(node.ctx, ast.Load):
            no(node, f"{key} is declared in the signature. Use another name here")
        if key not in limits:
            self.used.add(key)
            return
        kind = str(self.numbers[limits[key]].kind)
        up = self.up[node]
        if isinstance(up, ast.Compare):
            self.sign(up, node, kind)
            reading = up.comparators[0] if up.left is node else up.left
        elif isinstance(up, ast.Call) and name(up.func) in WORDS:
            if len(up.args) != 2 or up.args[1] is not node:
                no(up, f"write the reading first and the limit second: {name(up.func)}(reading, {key})")
            if name(up.func) != KINDS[kind].word:
                no(up, f"{key} is {kind}, so write {KINDS[kind].word}(…), not {name(up.func)}(…)")
            self.context(up, key)
            reading = up.args[0]
        elif isinstance(up, ast.Call) and name(up.func) in self.helpers and node in up.args:
            self.hand_over(up, limits)
            return
        else:
            no(node, f"{key} is a limit. Compare a reading with it inside check(…)")
        if self.pair and limits is self.limits and isinstance(reading, ast.Call) and name(reading.func) == "distance":
            if {name(arg) for arg in reading.args} == self.pair:
                self.numbers[key].pair_distance = True

    def sign(self, compare: ast.Compare, node: ast.Name, kind: str) -> None:
        """Check `reading <= limit`."""
        if len(compare.ops) > 1:
            no(compare, "two signs in a row. Give check(…) two comparisons: check(low <= x, x <= high)")
        self.context(compare, node.id)
        want = KINDS[kind].sign if node is compare.comparators[0] else KINDS[kind].mirror
        got = type(compare.ops[0])
        if got is not want:
            no(compare, f"{node.id} is {kind}, so compare with {SIGNS[want]}, not {SIGNS.get(got, 'this')}")

    def context(self, compare: ast.expr, key: str) -> None:
        """Reject truth tests before checking the direction of the comparison."""
        up = self.up[compare]
        if isinstance(up, ast.BoolOp):
            if isinstance(up.op, ast.And):
                no(compare, "`and` would drop a comparison. Give check(…) both, with a comma")
            no(compare, "`or` would drop a comparison, and check(…) needs every comparison to hold")
        if isinstance(up, ast.If | ast.While | ast.IfExp | ast.UnaryOp | ast.Assert | ast.comprehension):
            text = "is no yes or no. Return check(…) and let the engine decide, without Pass or Fail"
            no(compare, f"a comparison with the limit {key} {text}")
        if isinstance(up, ast.Expr):
            no(compare, "this comparison goes nowhere. Return check(…)")
        if not isinstance(up, ast.Call) or name(up.func) != "check" or compare not in up.args:
            no(compare, "write this comparison inside check(…)")

    def hand_over(self, call: ast.Call, limits: dict[str, str]) -> None:
        """Pass a limit on to a helper in the same file whose parameter has the type of the limit."""
        helper = self.helpers[str(name(call.func))]
        inside = {}
        for value, arg in zip(call.args, helper.args.args):
            if name(value) in limits:
                key = limits[str(name(value))]
                number, kind_of = self.numbers[key], limit_type(arg.annotation)
                if kind_of != (number.kind, number.of):
                    want = f"{number.kind}[{number.of}]"
                    no(value, f"{name(value)} is {want}. Give {arg.arg} in {helper.name}(…) that type to pass it on")
                inside[arg.arg] = key
        if not inside or len(call.args) != len(helper.args.args) or call.keywords or helper.args.defaults:
            no(call, IN_ORDER)
        self.placement(call)
        self.visit(helper, inside)

    def destination(self, node: ast.Call) -> ast.Return | ast.Call | None:
        """Find the return or emission that consumes this answer."""
        parent = self.up[node]
        answer: ast.AST = node
        while isinstance(parent, ast.IfExp) and parent.test is not answer:
            answer, parent = parent, self.up[parent]
        if isinstance(parent, ast.Return):
            return parent
        if isinstance(parent, ast.Lambda):
            answer, parent = parent, self.up[parent]
        if isinstance(parent, ast.Call) and name(parent.func) == "emit" and parent.args[1:2] == [answer]:
            return parent
        return None

    def placement(self, node: ast.Call) -> None:
        """Require a result to go directly to return or to the answer position of emit."""
        parent = self.destination(node)
        if isinstance(parent, ast.Return):
            return
        word = name(node.func)
        if word in self.helpers:
            if not parent or not isinstance(parent.args[1], ast.Lambda):
                returns = self.helpers[word].returns
                if returns is not None and name(returns) not in ("Result", "Checked", *ANSWERS):
                    no(
                        self.helpers[word],
                        f"{word} gives a value, so it cannot return Gap(…) or another answer. "
                        'For a gap write raise NoVerdict("cannot_measure", thing) there',
                    )
                no(node, f"return {word}(…) or send its answer with emit(other, lambda: {word}(…))")
            return
        if parent:
            if word == "Gap" and not isinstance(parent.args[1], ast.Lambda):
                no(node, "keep this gap on the other thing with emit(other, lambda: Gap(…))")
            if name(node.func) == "check" and len(node.args) > 1:
                no(node, "return a check with several readings from a helper before emitting it")
            return
        no(node, f"this {name(node.func)}(…) is not returned, so nobody sees it")

    @staticmethod
    def reason(node: ast.Call) -> None:
        """Require a nonempty literal reason."""
        match node.args:
            case [ast.Constant(str() as why)] if why.strip():
                if any(0xD800 <= ord(c) <= 0xDFFF for c in why) or not core.valid_reason(why):
                    no(
                        node,
                        "give a visible literal reason on one line, up to 512 UTF-8 bytes without control characters",
                    )
                return
        no(node, f'{name(node.func)} needs its reason as a text: {name(node.func)}("…")')

    def call(self, node: ast.Call, limits: dict[str, str]) -> None:
        """Check one answer."""
        word = name(node.func)
        if word in self.helpers and self.destination(node):
            if any(name(arg) in limits for arg in node.args):
                self.hand_over(node, limits)
            else:
                helper = self.helpers[word]
                if any(name(option.value) in limits for option in node.keywords):
                    no(node, IN_ORDER)
                for part in ast.walk(helper):
                    if isinstance(part, ast.Name) and part.id in self.limits:
                        one = self.numbers[part.id]
                        no(
                            part,
                            f"{part.id} is a limit of the rule. Hand it on: {word}(…, {part.id}), "
                            f"and declare {part.id}: {one.kind}[{one.of}] in {word}",
                        )
                if name(helper.returns) != "Result":
                    no(helper, f"write -> Result on {word} to return a decision, skip or gap")
                if len(node.args) != len(helper.args.args) or node.keywords or helper.args.defaults:
                    no(node, IN_ORDER)
                self.visit(helper, {})
        if word == "check":
            self.check(node, limits)
        if word in ("Skip", "Fail"):
            self.reason(node)
        if word in ("Pass", "Fail"):
            # Still diagnose a misplaced comparison or an unchecked limit first.
            self.unnumbered = self.unnumbered or node
            if word == "Pass" and (node.args or node.keywords):
                no(node, "Pass takes no arguments. Write Pass()")
            if word == "Fail" and any(k.arg in (None, "could_grow", "self") for k in node.keywords):
                no(node, "give Fail a reason and named places")
        if word == "Skip" and node.keywords:
            no(node, "Skip takes only a literal reason")
        parent = self.up[node]
        if word == "Gap":
            if len(node.args) != 2 or node.keywords:
                no(node, "give Gap a literal reason and the thing it is about")
            reason = node.args[0]
            if not isinstance(reason, ast.Constant) or not isinstance(reason.value, str) or not reason.value.strip():
                no(node, 'give Gap a literal reason, such as Gap("cannot_measure", chute)')
            if isinstance(parent, ast.keyword) and parent.arg == "could_grow":
                return
        if word == "emit":
            if not isinstance(parent, ast.Expr) or len(node.args) < 2:
                no(node, "write emit(other, answer) on its own line")
            if (node.keywords or len(node.args) > 2) and not isinstance(node.args[1], ast.Lambda):
                no(node, "format 4 needs a lambda at a station. Write emit(other, lambda: check(…), along=place)")
        if word in ANSWERS:
            self.placement(node)

    def check(self, node: ast.Call, limits: dict[str, str]) -> None:
        """Each check holds every limit of the rule once."""
        keys: list[str] = []
        for one in node.args:
            found = []
            for part in ast.walk(one):
                if isinstance(part, ast.Name) and part.id in limits:
                    self.name(part, limits)
                    found.append(limits[part.id])
            if not found:
                if not self.numbers:
                    no(
                        one,
                        "check(…) compares a reading with a limit from the signature. Declare it there, such as "
                        f"max_side_mm: AtMost[Length] = {default('max_side_mm', 'AtMost', 'Length')}, and write "
                        "reading <= max_side_mm",
                    )
                no(
                    one,
                    f"check(…) takes comparisons with a limit from the signature, and this is none. Write "
                    f"{self.form()}",
                )
            if len(found) != 1 or not (isinstance(one, ast.Compare) or is_call(one, *WORDS)):
                no(one, "give each reading one comparison with a limit")
            keys += found
            self.used.update(found)
        if not keys:
            no(node, "check(…) needs a comparison")
        for key in keys:
            if keys.count(key) > 1:
                no(node, f"this check compares with {key} twice")
        for key, number in self.numbers.items():
            if number.kind and key not in keys:
                no(
                    node,
                    f"this check leaves out {key}. Each check needs every limit of its rule: {self.form()}. "
                    "A rule that compares only some of them on a path keeps the old form",
                )
        for option in node.keywords:
            if option.arg is None:
                no(node, "write each place directly in check(…)")
            if isinstance(option.value, ast.Dict):
                no(node, "write each place by its name: check(…, near=place)")
            if option.arg == "could_grow":
                if len(node.args) > 1:
                    no(node, "could_grow takes a check with one comparison")
                if not is_call(option.value, "Gap"):
                    no(node, "could_grow takes a gap: could_grow=Gap(reason, about)")

    def answer(self, node: ast.Return, emits: bool) -> None:
        """Check one return."""
        if node.value is None:
            if emits:
                return
            no(node, f"this path returns no answer. Write {self.nothing()}")
        if is_call(node.value, "emit"):
            no(node, "write emit(other, answer) on its own line, without return, and end the rule with return Done()")
        if emits and not is_call(node.value, "Done", "Gap"):
            no(
                node,
                "this rule sends its answers with emit(…), so write return Done() on every path, also an early one",
            )
        if is_call(node.value, "Done") and not emits:
            no(
                node,
                "Done() ends a rule that calls emit(…) itself, not in a helper. If a helper has it, write "
                "emit(other, lambda: helper(…)) here. With nothing to compare write "
                'return Skip("why there is nothing to compare")',
            )


def _pairs(judge: ast.FunctionDef, decorator: ast.Call, numbers: dict[str, Number]) -> bool:
    options = {item.arg: item.value for item in decorator.keywords}
    each = options.get("each")
    if isinstance(each, ast.Name) and each.id == "pairs":
        no(each, "call pairs with a kind and a distance, such as pairs(Post, within=m(1))")
    if not isinstance(each, ast.Call) or name(each.func) != "pairs":
        return False
    if len(each.args) == 1 and isinstance(each.args[0], ast.Attribute):
        no(each, f"for a link, write each={ast.unparse(each.args[0])}")
    if len(each.keywords) != 1 or each.keywords[0].arg != "within":
        no(each, "give pairs a distance, such as within=meters(1)")
    if isinstance(each.keywords[0].value, ast.Constant):
        no(each, f"within needs a unit, such as within=m({each.keywords[0].value.value})")
    if "reach" in options or "horizon" in options:
        no(each, "within sets the search bounds for pairs. Leave out reach and horizon")
    kinds = [name(arg) for arg in each.args]
    if len(kinds) not in (1, 2) or not all(kinds):
        no(each, "write pairs(Post, within=meters(1)) or pairs(Post, Slide, within=meters(2))")
    if len(kinds) == 2 and kinds[0] == kinds[1]:
        no(each.args[1], "give the same kind just once in pairs")
    subjects = [arg for arg in judge.args.args if arg.arg not in numbers]
    if len(subjects) != 2:
        no(judge, "give the rule both members of the pair before the numbers")
    for arg, kind in zip(subjects, (kinds[0], kinds[-1])):
        if name(arg.annotation) != kind:
            no(arg, f"pairs needs {arg.arg}: {kind}")
    return True


WHEN = 'When({"age_group": "toddlers"}, limits={"max_gap_mm": mm(200)})'
OPTIONS = ("version", "each", "reach", "horizon", "severity", "trial", "when", "exceptions")


def parameter(key: str, kind: str | None, of: str, value: object = "…", why: str = "…", ends: str = "") -> str:
    """One number of the rule as a parameter."""
    return f"{key}: {f'{kind}[{of}]' if kind else of} = {default(key, kind, of, value, why, ends)}"


def moved(decorator: ast.Call, own: dict[str, Own]) -> str:
    """The limits and inputs of an old decorator, written as parameters. Empty if one is not plain enough."""
    found = []
    for item in decorator.keywords:
        for one in (
            [item.value] if item.arg == "limit" else getattr(item.value, "elts", []) if item.arg == "numbers" else []
        ):
            if not isinstance(one, ast.Call) or not one.args or not isinstance(one.args[0], ast.Constant):
                return ""
            kind, key, given = name(one.func), str(one.args[0].value), {k.arg: k.value for k in one.keywords}
            of = name(one.args[1]) if len(one.args) > 1 else "int"
            of = own.get(of, of) if of else of
            if kind not in (*KINDS, "Input") or not of or "exact" in given:
                return ""
            value, why, ends = given.get("value"), given.get("why"), given.get("range")
            span = ""
            if isinstance(ends, ast.Tuple | ast.List) and len(ends.elts) == 2:
                span = f", range=({', '.join(spelled(key, of, ast.unparse(end)) for end in ends.elts)})"
            text = str(why.value) if isinstance(why, ast.Constant) else "…"
            number = ast.unparse(value) if value else "…"
            found.append(parameter(key, None if kind == "Input" else kind, of, number, text, span))
    return ", ".join(found)


def read(
    tree: ast.Module, judge: ast.FunctionDef, decorator: ast.Call, beside: bool | None, literal: Literals
) -> dict[str, Number]:
    """Check the entire rule before running any of it. A blank side file still counts."""
    if any(item.arg is None for item in decorator.keywords):
        no(decorator, "write the options directly on @rule")
    own: dict[str, Own] = {}
    for one in tree.body:
        if isinstance(one, ast.ImportFrom) and one.module != "loxodrome.rules":
            for item in one.names:
                word = item.asname or item.name
                own[word] = Own(word)
                own[word].file, own[word].source, own[word].called = literal.file, one, item.name
    if any(item.arg in ("limit", "numbers") for item in decorator.keywords):
        no(
            decorator,
            "the numbers stand in the signature now. Remove limit= and numbers= from @rule and give the rule "
            + (moved(decorator, own) or "each as a parameter, such as " + parameter("max_side_mm", "AtMost", "Length")),
        )
    numbers = read_numbers(judge, beside, literal, own)
    checker = Checker(tree, judge, numbers, own)
    checker.leftovers()
    paired = _pairs(judge, decorator, numbers)
    if paired:
        checker.pair = {arg.arg for arg in judge.args.args[:2]}
        for node in checker.up:
            if isinstance(node, ast.Call) and name(node.func) == "emit":
                if checker.limits:
                    no(node, "pairs sends each answer. Return a check instead of calling emit")
                partner = judge.args.args[1].arg
                if not node.args or name(node.args[0]) != partner:
                    no(node, f"send this pair's answer to its partner with emit({partner}, …)")
    for arg in judge.args.args:
        if arg.arg not in numbers:
            check_subject(arg, own)
    checker.run()
    for item in decorator.keywords:
        if item.arg not in OPTIONS:
            hint = f"It takes {', '.join(OPTIONS)}"
            if item.arg == "why":
                hint = 'Give each limit its own: limit(…, why="…")'
            elif str(item.arg).startswith("except"):
                hint = f"The except of a file becomes exceptions=[{WHEN}]"
            no(item.value, f"@rule has no option {item.arg}. {hint}")
        if item.arg == "each" and isinstance(item.value, ast.List | ast.Tuple):
            no(item.value, "for each pair of neighbours write each=pairs(Post, within=m(2))")
        if item.arg == "exceptions" and isinstance(item.value, ast.List):
            for change in item.value.elts:
                words = ("where", "any_of", "limits", "severity", "why", "off")
                if not is_call(change, "When") or any(k.arg not in words for k in getattr(change, "keywords", ())):
                    no(
                        change,
                        f"write an exception as {WHEN}, or with off=True",
                    )
    if checker.unnumbered and checker.limits:
        no(
            checker.unnumbered,
            "a rule with limits must return check(…). Pass or Fail would bypass a comparison. "
            'If this path has nothing to compare, write return Skip("why")',
        )
    if not checker.limits and not checker.unnumbered:
        no(judge, "give a decision with Pass() or Fail(…) or declare a limit for check(…)")
    if not checker.limits and any(k.arg == "horizon" for k in decorator.keywords):
        no(decorator, "a decision has no limit for a horizon")
    if name(judge.returns) != "Result" or len(judge.decorator_list) != 1:
        no(
            judge,
            "write @rule alone above the function"
            if name(judge.returns) == "Result"
            else "a plain check returns Result. Write -> Result here",
        )
    _imports(tree, judge, numbers, checker.up, paired)

    def valid(value: ast.expr | None) -> bool:
        if isinstance(value, ast.IfExp):
            return valid(value.body) and valid(value.orelse)
        return is_call(value, *ANSWERS, *checker.scopes)

    for answer in checker.returns:
        if not valid(answer.value):
            no(
                answer,
                f"return an answer: {checker.form()}. With nothing to compare "
                f'{checker.nothing()}. If it cannot be known, return Gap("cannot_measure", thing)',
            )
    # Format 4 puts the primary first, then additional limits, then inputs.
    return dict(sorted(numbers.items(), key=lambda item: item[1].kind is None))


def _imports(
    tree: ast.Module, judge: ast.FunctionDef, numbers: dict[str, Number], parents: dict[ast.AST, ast.AST], paired: bool
) -> None:
    """Only lower direct imports whose names still mean what the author wrote."""
    # A short name such as s can still be an unrelated local in an old rule.
    symbols = {node.id for expr in judge.args.defaults for node in ast.walk(expr) if isinstance(node, ast.Name)}
    reserved = {"mm", "meters", *KINDS, *WORDS, *ANSWERS, "rule", "limit", "setting", "Result", "Checked"}
    reserved.update(UNITS.keys() & symbols)
    reserved.update(("emit", "distance", "height_at", "knows_height", "When", "Length"))
    if any(is_call(node, "m") for node in parents):
        reserved.add("m")
    if paired:
        reserved.add("pairs")
    direct: set[str] = set()
    for statement in tree.body:
        if not isinstance(statement, (ast.Import, ast.ImportFrom)):
            continue
        ours = isinstance(statement, ast.ImportFrom) and statement.module == "loxodrome.rules" and not statement.level
        for item in statement.names:
            key = item.asname or item.name
            if key == "*":
                no(statement, "name the imports of a plain check")
            if ours and (
                item.name == "Height"
                or item.name in UNITS
                or item.name in {unit.kind.__name__ for unit in UNITS.values()}
            ):
                reserved.add(item.name)
            if key in reserved:
                if not ours or item.asname or key in direct or statement.lineno > judge.lineno:
                    no(statement, f"write from loxodrome.rules import {key} above @rule, without an alias")
                direct.add(key)
    for number in numbers.values():
        for amount in (number.value, number.round_to, *(number.range or ())):
            if isinstance(amount, Amount) and amount.word in UNITS and number.of not in direct:
                no(number.arg, f"the schema's {number.of} and the built-in {number.of} cannot mix")
    for node in parents:
        if isinstance(node, ast.Name) and node.id in reserved:
            if any(
                isinstance(one, ast.Name) and one.id == node.id and one.ctx.__class__ is ast.Store for one in parents
            ):
                no(node, f"{node.id} is a word of loxodrome.rules. Give your variable another name")
            if node.id not in direct or not isinstance(node.ctx, ast.Load):
                no(node, f"write from loxodrome.rules import {node.id} above @rule and keep that name")
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in reserved:
            no(node, f"use another name for {node.name}")
        if isinstance(node, ast.arg) and node.arg in reserved:
            no(node, f"use another name for {node.arg}")
    if len(judge.args.args) - len(numbers) not in (1, 2):
        no(judge, "give the rule one subject or both ends of a link before the numbers")
