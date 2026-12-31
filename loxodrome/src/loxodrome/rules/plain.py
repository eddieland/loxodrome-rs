"""Read plain rule signatures and check every use before loading trusted examples."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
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


def no(node: ast.expr | ast.stmt | ast.arg, text: str) -> NoReturn:
    """Refuse at this line."""
    raise Refused(f"line {node.lineno}: {text}")


def name(node: ast.AST | None) -> str | None:
    """The name, if it is just one."""
    return node.id if isinstance(node, ast.Name) else None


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
        no(node, f"{key}: write the number itself, such as mm(1500). The build reads it without running the file")

    def _amount(self, node: ast.expr, word: str, arg: ast.expr, unit: str, key: str) -> Amount:
        if word in ("pct", "mm_per_m", "Slope") and isinstance(arg, ast.BinOp):
            no(arg, "For a grade, write slope(fall, run). For a five percent limit, write pct(5).")
        count = self(arg, key)
        if type(count) not in (int, float):
            raise self.refused(node.lineno)
        return Amount(word, count, unit)


def limit_type(hint: ast.expr | None) -> tuple[str | None, str | None]:
    """The kind of a limit and what it holds, or None and a plain type."""
    match hint:
        case ast.Subscript(ast.Name(kind), ast.Name(of)) if kind in KINDS:
            return kind, of
    return None, name(hint)


def read_number(arg: ast.arg, default: ast.expr | None, beside: bool | None, literal: Literals) -> Number | None:
    """Read one parameter of the rule. None for a thing of the map."""
    key = arg.arg
    kind, of = limit_type(arg.annotation)
    want = "limit" if kind else "setting"
    if default is None:
        if kind or of in ("Length", "int"):
            no(arg, f"{key} has no number. Give it a default: {want}(…)")
        return None
    if not isinstance(default, ast.Call) or name(default.func) not in ("limit", "setting"):
        no(arg, f"{key}: write its default as {want}(…), with a reason")
    if name(default.func) != want:
        no(arg, f"{key} is {'a limit' if kind else 'no limit'}, so write {want}(…)")
    if not of or len(default.args) > 1:
        no(arg, f"{key}: give one literal number and its type")
    given: dict[str, Any] = {}
    for option in default.keywords:
        if option.arg not in ("exact", "round_to", "range", "why") or option.arg in given:
            no(option.value, f"{key}: write each of exact, round_to, range and why at most once")
        given[option.arg] = literal(option.value, key)
        if option.arg == "round_to" and isinstance(option.value, ast.Call) and option.value.args:
            literal.steps.add(option.value.args[0])
        elif option.arg == "round_to" and isinstance(option.value, ast.BinOp):  # 0.5 * mm
            literal.steps.add(option.value.left)
    value = literal(default.args[0], key) if default.args else None
    number = Number(kind, of, value, arg, default, **given)
    if not default.args:
        if not beside:
            no(arg, f"{key} has no number, here or in a .toml file")
        if given.keys() & {"range", "why"}:
            no(arg, f"{key}: its number is in the .toml file, so its range and reason belong there too")
    else:
        check_number(arg, number, beside)
    if not kind or of == "int":
        if given.keys() & {"exact", "round_to"}:
            no(arg, f"{key}: only a limit on a quantity takes exact or round_to")
    elif ("exact" in given) == ("round_to" in given) or ("exact" in given and number.exact is not True):
        no(arg, f"{key}: say how it compares: exact=True, or round_to=mm(1)")
    elif "round_to" in given:
        if not isinstance(number.round_to, Amount) or number.round_to.count <= 0:
            no(arg, f"{key}: round_to takes a step with a unit, such as mm(1)")
        step = number.round_to
        if not matches(key, number, step):
            no(arg, f"{key}: round_to must use the quantity and unit of the limit")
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
        no(arg, f"{key} has a number here, and there is a .toml file beside the rule. Keep the numbers in one place")
    if not isinstance(value, Amount | int | float) or isinstance(value, bool):
        no(arg, f"{key}: {value!r} is no number")
    if number.of == "int":
        if isinstance(value, Amount):
            no(arg, f"{key} is a count, so {value} does not fit. Write a bare number")
        if not isinstance(value, int):
            no(arg, f"{key} is a count, so write a whole number")
    elif not isinstance(value, Amount):
        unit = {"Slope": "pct", "AreaSize": "m2", "Angle": "deg", "Speed": "m_per_s", "Duration": "s"}.get(
            number.of, "mm"
        )
        no(arg, f"{key} is a {number.of}, so give the number its unit, such as {unit}({value})")
    elif not key.endswith(suffix(unit := value.unit)):
        why = "profiles and reports show the bare number under that name"
        no(arg, f"{key} is given in {unit}, so its name must end in {suffix(unit)}: {why}")
    elif not matches(key, number, value):
        no(arg, f"{key}: give a {number.of} in the unit of its name")
    if not isinstance(number.why, str) or not number.why.strip():
        no(arg, f'{key} has no reason. Add why="…"')
    if ends is None:
        return
    if not isinstance(ends, tuple) or len(ends) != 2:
        no(arg, f"{key}: range takes two numbers, the lowest and the highest")
    if any(not matches(key, number, one) for one in ends):
        like = Amount(value.word, 1000, value.unit) if isinstance(value, Amount) else 1
        no(arg, f"{key}: write its range like its number, such as {like}")
    if base(ends[0]) > base(ends[1]):
        no(arg, f"{key}: its range runs backwards")
    if not base(ends[0]) <= base(value) <= base(ends[1]):
        no(arg, f"{key}: {value} lies outside its own range")


def read_numbers(judge: ast.FunctionDef, beside: bool | None, literal: Literals) -> dict[str, Number]:
    """All limits and settings of the rule, in the order of its signature."""
    if judge.args.kwonlyargs or judge.args.posonlyargs or judge.args.vararg or judge.args.kwarg:
        no(judge, "write the subjects and numbers as ordinary parameters")
    args, defaults = judge.args.args, judge.args.defaults
    padded = [None] * (len(args) - len(defaults)) + defaults
    found = {arg.arg: read_number(arg, default, beside, literal) for arg, default in zip(args, padded)}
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
            raise SchemaError(f"{why} needs a number of the same kind")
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

    def __init__(self, tree: ast.Module, judge: ast.FunctionDef, numbers: dict[str, Number]) -> None:
        self.judge, self.numbers = judge, numbers
        self.helpers = {one.name: one for one in tree.body if isinstance(one, ast.FunctionDef) and one is not judge}
        # Index parents once. Examples can be longer than the rule itself.
        self.up = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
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
                no(self.judge, f"{key} is declared and never {'checked' if number.kind else 'used'}")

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
            no(function, "emit in the rule itself and return one answer from the helper")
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
            no(function.body[-1], "the rule can end here without an answer. Return one on every path")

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
            text = "is no yes or no. Return check(…) and let the engine decide"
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
            no(call, "pass each helper argument once in order, including its limits")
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
                if name(helper.returns) != "Result":
                    no(helper, f"write -> Result on {word} to return a decision, skip or gap")
                if len(node.args) != len(helper.args.args) or node.keywords or helper.args.defaults:
                    no(node, "pass each helper argument once in order")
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
                no(one, "check(…) takes comparisons with a limit from the signature, and this is none")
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
                no(node, f"this check leaves out {key}. Each check needs every limit of its rule")
        for option in node.keywords:
            if option.arg is None:
                no(node, "write each place directly in check(…)")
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
            no(node, "this path returns no answer")
        if emits and not is_call(node.value, "Done", "Gap"):
            no(node, "this rule sends its answers with emit(…), so end it with Done()")
        if is_call(node.value, "Done") and not emits:
            no(node, "Done() says that answers were sent with emit(…), and none were")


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


def read(
    tree: ast.Module, judge: ast.FunctionDef, decorator: ast.Call, beside: bool | None, literal: Literals
) -> dict[str, Number]:
    """Check the entire rule before running any of it. A blank side file still counts."""
    if any(item.arg is None for item in decorator.keywords):
        no(decorator, "write the options directly on @rule")
    if any(item.arg in ("limit", "numbers") for item in decorator.keywords):
        no(decorator, "keep the numbers in one place. Remove limit= and numbers= from @rule")
    numbers = read_numbers(judge, beside, literal)
    checker = Checker(tree, judge, numbers)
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
    checker.run()
    if checker.unnumbered and checker.limits:
        no(checker.unnumbered, "a rule with limits must return check(…). Pass or Fail would bypass a comparison")
    if not checker.limits and not checker.unnumbered:
        no(judge, "give a decision with Pass() or Fail(…) or declare a limit for check(…)")
    if not checker.limits and any(k.arg == "horizon" for k in decorator.keywords):
        no(decorator, "a decision has no limit for a horizon")
    if name(judge.returns) != "Result" or len(judge.decorator_list) != 1:
        no(judge, "write @rule above a function returning Result")
    _imports(tree, judge, numbers, checker.up, paired)

    def valid(value: ast.expr | None) -> bool:
        if isinstance(value, ast.IfExp):
            return valid(value.body) and valid(value.orelse)
        return is_call(value, *ANSWERS, *checker.scopes)

    for answer in checker.returns:
        if not valid(answer.value):
            no(answer, "return a check, a decision, a gap, a skip, Done() or a helper that checks the limits")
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
            if node.id not in direct or not isinstance(node.ctx, ast.Load):
                no(node, f"write from loxodrome.rules import {node.id} above @rule and keep that name")
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in reserved:
            no(node, f"use another name for {node.name}")
        if isinstance(node, ast.arg) and node.arg in reserved:
            no(node, f"use another name for {node.arg}")
    for arg in judge.args.args:
        if arg.arg not in numbers and not name(arg.annotation):
            no(arg, "give each subject its kind directly, such as chute: Chute")
    if len(judge.args.args) - len(numbers) not in (1, 2):
        no(judge, "give the rule one subject or both ends of a link before the numbers")
