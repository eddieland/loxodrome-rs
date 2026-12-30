"""Prototype of the build check. Read a rule in the new spelling, refuse what spec.md lists, or print it as of today.

Works on the source alone and never runs it. The result has no settings: they stay in the .toml file beside the rule.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from typing import Any, NoReturn


class Refused(Exception):
    """The message that the build should give, after its line."""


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
SIGNS = {ast.LtE: "<=", ast.GtE: ">=", ast.Lt: "<", ast.Gt: ">", ast.Eq: "==", ast.NotEq: "!="}
ANSWERS = ("check", "Pass", "Fail", "Skip", "Gap", "Done")
#: Each word that makes a length: its unit, and how many micrometres that is.
UNITS = {"mm": ("mm", 1_000), "meters": ("m", 1_000_000)}
#: Kinds drawn as a point stand for their place. The real build has the schema.
POINTS = ("Post",)


@dataclass(frozen=True)
class Amount:
    """A number with a unit, as written."""

    word: str
    count: float

    @property
    def base(self) -> float:
        """In micrometres."""
        return self.count * UNITS[self.word][1]

    def __str__(self) -> str:
        return f"{self.word}({self.count})"


@dataclass
class Number:
    """One declared limit or setting."""

    kind: str | None
    of: str
    value: Any
    exact: bool = False
    round_to: Amount | None = None
    range: tuple[Any, Any] | None = None
    why: str | None = None


@dataclass
class Scope:
    """A function with the limits that it can see, each with the name that the rule declared."""

    function: ast.FunctionDef
    limits: dict[str, str]
    kinds: dict[str, str]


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
    return value.base if isinstance(value, Amount) else value


def literal(node: ast.expr, key: str) -> Any:
    """What is written there. Nothing runs."""
    match node:
        case ast.Constant(value):
            return value
        case ast.Call(ast.Name(word), [ast.Constant(int() | float() as count)], []) if word in UNITS:
            return Amount(word, count)
        case ast.Tuple(items):
            return tuple(literal(one, key) for one in items)
        case ast.List(items):
            return [literal(one, key) for one in items]
        case ast.Dict(keys, values) if None not in keys:
            return {literal(k, key): literal(v, key) for k, v in zip(keys, values) if k}
    no(node, f"{key}: write the number itself, such as mm(1500). The build reads it without running the file")


def limit_type(hint: ast.expr | None) -> tuple[str | None, str | None]:
    """The kind of a limit and what it holds, or None and a plain type."""
    match hint:
        case ast.Subscript(ast.Name(kind), ast.Name(of)) if kind in KINDS:
            return kind, of
    return None, name(hint)


def check_value(value: Any, number: Number) -> str | None:
    """What is wrong with a number that an exception or a profile gives, or None."""
    if number.round_to and base(value) % number.round_to.base:
        return f"{value} is no multiple of its step {number.round_to}"
    if number.range and not base(number.range[0]) <= base(value) <= base(number.range[1]):
        return f"{value} lies outside its range"
    return None


def check_profile(numbers: dict[str, Number], profile: dict[str, float]) -> None:
    """Refuse a profile when it loads. Its bare numbers have the unit that their name ends in."""
    words = {unit: word for word, (unit, _) in UNITS.items()}
    for key, count in profile.items():
        if key not in numbers:
            raise Refused(f"the profile names {key}, and the rule declares no such number")
        number = numbers[key]
        value = count if number.of == "int" else Amount(words[key.rsplit("_", 1)[1]], count)
        if wrong := check_value(value, number):
            raise Refused(f"the profile for {key}: {wrong}")


def read_number(arg: ast.arg, default: ast.expr | None, toml: dict[str, Any] | None) -> Number | None:
    """Read one parameter of the rule. None for a thing of the map."""
    key = arg.arg
    kind, of = limit_type(arg.annotation)
    want = "limit" if kind else "setting"
    if default is None:
        if kind or of in ("Length", "int"):
            no(arg, f"{key} has no number. Give it a default: {want}(…)")
        return None
    if not is_call(default, "limit", "setting") or not isinstance(default, ast.Call):
        no(arg, f"{key}: write its default as {want}(…), with a reason")
    if name(default.func) != want:
        no(arg, f"{key} is {'a limit' if kind else 'no limit'}, so write {want}(…)")
    given = {str(one.arg): literal(one.value, key) for one in default.keywords}
    value = literal(default.args[0], key) if default.args else None
    number = Number(kind, str(of), value, **given)
    if value is None:
        if not toml or key not in toml:
            no(arg, f"{key} has no number, here or in a .toml file")
        if given.keys() & {"range", "why"}:
            no(arg, f"{key}: its number is in the .toml file, so its range and reason belong there too")
    else:
        check_number(arg, number, toml)
    if not kind or of == "int":
        if given.keys() & {"exact", "round_to"}:
            no(arg, f"{key}: only a limit on a quantity takes exact or round_to")
    elif (number.exact is True) == ("round_to" in given) or number.exact not in (True, False):
        no(arg, f"{key}: say how it compares: exact=True, or round_to=mm(1)")
    elif "round_to" in given:
        if not isinstance(number.round_to, Amount) or number.round_to.count <= 0:
            no(arg, f"{key}: round_to takes a step with a unit, such as mm(1)")
        for one in [value, *(number.range or ())]:
            if one is not None and base(one) % number.round_to.base:
                step = number.round_to
                no(arg, f"{key}: {one} is no multiple of its step {step}, so the rounded reading could never equal it")
    return number


def check_number(arg: ast.arg, number: Number, toml: dict[str, Any] | None) -> None:
    """Refuse a number, range or reason that cannot be meant."""
    key, value, ends = arg.arg, number.value, number.range
    if toml is not None:
        no(arg, f"{key} has a number here, and there is a .toml file beside the rule. Keep the numbers in one place")
    if not isinstance(value, Amount | int | float) or isinstance(value, bool):
        no(arg, f"{key}: {value!r} is no number")
    if number.of == "int":
        if isinstance(value, Amount):
            no(arg, f"{key} is a count, so {value} does not fit. Write a bare number")
        if not isinstance(value, int):
            no(arg, f"{key} is a count, so write a whole number")
    elif not isinstance(value, Amount):
        no(arg, f"{key} is a {number.of}, so give the number its unit, such as mm({value})")
    elif not key.endswith("_" + (unit := UNITS[value.word][0])):
        why = "profiles and reports show the bare number under that name"
        no(arg, f"{key} is given in {unit}, so its name must end in _{unit}: {why}")
    if not isinstance(number.why, str) or not number.why.strip():
        no(arg, f'{key} has no reason. Add why="…"')
    if ends is None:
        return
    if not isinstance(ends, tuple) or len(ends) != 2:
        no(arg, f"{key}: range takes two numbers, the lowest and the highest")
    if any(isinstance(one, Amount) != isinstance(value, Amount) for one in ends):
        like = Amount(value.word, 1000) if isinstance(value, Amount) else 1
        no(arg, f"{key}: write its range like its number, such as {like}")
    if base(ends[0]) > base(ends[1]):
        no(arg, f"{key}: its range runs backwards")
    if not base(ends[0]) <= base(value) <= base(ends[1]):
        no(arg, f"{key}: {value} lies outside its own range")


def read_numbers(judge: ast.FunctionDef, toml: dict[str, Any] | None) -> dict[str, Number]:
    """All limits and settings of the rule, in the order of its signature."""
    args, defaults = judge.args.args, judge.args.defaults
    padded = [None] * (len(args) - len(defaults)) + defaults
    found = {arg.arg: read_number(arg, default, toml) for arg, default in zip(args, padded)}
    return {key: number for key, number in found.items() if number}


def check_exceptions(call: ast.Call, numbers: dict[str, Number]) -> None:
    """Look at the limits that `When(…, limits=…)` replaces."""
    for option in call.keywords:
        if option.arg != "exceptions" or not isinstance(option.value, ast.List):
            continue
        for when in option.value.elts:
            for one in when.keywords if isinstance(when, ast.Call) else []:
                for key, value in (literal(one.value, "exceptions") if one.arg == "limits" else {}).items():
                    if key not in numbers:
                        no(one.value, f"an exception names {key}, and the rule declares no such limit")
                    if isinstance(value, Amount) != (numbers[key].of != "int"):
                        no(one.value, f"the exception for {key} needs a number of the same kind")
                    if wrong := check_value(value, numbers[key]):
                        no(one.value, f"the exception for {key}: {wrong}")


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
        self.up = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        self.used: set[str] = set()
        self.scopes: dict[str, Scope] = {}

    def run(self) -> None:
        """Start at the rule. Helpers follow from the calls that hand them a limit."""
        self.visit(self.judge, {key: key for key, one in self.numbers.items() if one.kind})
        for key, number in self.numbers.items():
            if key not in self.used:
                no(self.judge, f"{key} is declared and never {'checked' if number.kind else 'used'}")

    def visit(self, function: ast.FunctionDef, limits: dict[str, str]) -> None:
        """Check one function."""
        before = self.scopes.get(function.name)
        if before:
            if before.limits != limits:
                raise NotImplementedError(f"{function.name} gets different limits from two calls")
            return
        kinds = {arg.arg: str(name(arg.annotation)) for arg in function.args.args}
        self.scopes[function.name] = scope = Scope(function, limits, kinds)
        nodes = [node for one in function.body for node in ast.walk(one)]
        for node in nodes:
            match node:
                case ast.For(ast.Name(one), ast.Call(ast.Name("near"), [ast.Name(kind), *_])):
                    kinds[one] = kind
        emits = any(is_call(node, "emit") for node in nodes)
        for node in nodes:
            if isinstance(node, ast.Name):
                self.name(node, scope)
            elif isinstance(node, ast.Call):
                self.call(node, scope)
            elif isinstance(node, ast.Return):
                self.answer(node, emits)
        if function is self.judge and not ends_with_answer(function.body):
            no(function.body[-1], "the rule can end here without an answer. Return one on every path")

    def name(self, node: ast.Name, scope: Scope) -> None:
        """Check one use of a name that may be a limit."""
        key = node.id
        if scope.function is self.judge and key in self.numbers:
            if isinstance(node.ctx, ast.Store):
                no(node, f"{key} is declared in the signature. Use another name here")
            self.used.add(key)
        if key not in scope.limits:
            return
        kind = str(self.numbers[scope.limits[key]].kind)
        up = self.up[node]
        if isinstance(up, ast.Compare):
            self.sign(up, node, kind)
        elif isinstance(up, ast.Call) and name(up.func) in WORDS:
            if len(up.args) != 2 or up.args[1] is not node:
                no(up, f"write the reading first and the limit second: {name(up.func)}(reading, {key})")
            if name(up.func) != KINDS[kind].word:
                no(up, f"{key} is {kind}, so write {KINDS[kind].word}(…), not {name(up.func)}(…)")
            self.place(up)
        elif isinstance(up, ast.Call) and name(up.func) in self.helpers and node in up.args:
            self.hand_over(up, node, scope)
        else:
            no(node, f"{key} is a limit. Compare a reading with it inside check(…)")

    def sign(self, compare: ast.Compare, node: ast.Name, kind: str) -> None:
        """Check `reading <= limit`."""
        up = self.up[compare]
        if len(compare.ops) > 1:
            no(compare, "two signs in a row. Give check(…) two comparisons: check(low <= x, x <= high)")
        if isinstance(up, ast.BoolOp):
            if isinstance(up.op, ast.And):
                no(compare, "`and` would drop a comparison. Give check(…) both, with a comma")
            no(compare, "`or` would drop a comparison, and check(…) needs every comparison to hold")
        if isinstance(up, ast.If | ast.While | ast.IfExp | ast.UnaryOp | ast.Assert | ast.comprehension):
            text = "is no yes or no. Return check(…) and let the engine decide"
            no(compare, f"a comparison with the limit {node.id} {text}")
        self.place(compare)
        want = KINDS[kind].sign if node is compare.comparators[0] else KINDS[kind].mirror
        got = type(compare.ops[0])
        if got is not want:
            no(compare, f"{node.id} is {kind}, so compare with {SIGNS[want]}, not {SIGNS.get(got, 'this')}")

    def place(self, comparison: ast.expr) -> None:
        """A comparison stands directly in a check."""
        up = self.up[comparison]
        if isinstance(up, ast.Expr):
            no(comparison, "this comparison goes nowhere. Return check(…)")
        if not isinstance(up, ast.Call) or name(up.func) != "check" or comparison not in up.args:
            no(comparison, "write this comparison inside check(…)")

    def hand_over(self, call: ast.Call, node: ast.Name, scope: Scope) -> None:
        """Pass a limit on to a helper in the same file whose parameter has the type of the limit."""
        helper = self.helpers[str(name(call.func))]
        inside = {}
        for value, arg in zip(call.args, helper.args.args):
            if name(value) in scope.limits:
                key = scope.limits[str(name(value))]
                number, kind_of = self.numbers[key], limit_type(arg.annotation)
                if kind_of != (number.kind, number.of):
                    want = f"{number.kind}[{number.of}]"
                    no(value, f"{name(value)} is {want}. Give {arg.arg} in {helper.name}(…) that type to pass it on")
                inside[arg.arg] = key
        self.visit(helper, inside)

    def call(self, node: ast.Call, scope: Scope) -> None:
        """Check one answer."""
        word = name(node.func)
        if word == "check":
            self.check(node, scope)
        if word in ("Fail", "Skip"):
            match node.args:
                case [ast.Constant(str() as why)] if why.strip():
                    pass
                case _:
                    no(node, f'{word} needs its reason as a text: {word}("…")')
        if word in ANSWERS and isinstance(self.up[node], ast.Expr):
            no(node, f"this {word}(…) is not returned, so nobody sees it")

    def check(self, node: ast.Call, scope: Scope) -> None:
        """Each check holds every limit of the rule once."""
        keys: list[str] = []
        for one in node.args:
            found = [scope.limits[part.id] for part in ast.walk(one) if name(part) in scope.limits]
            if not found:
                no(one, "check(…) takes comparisons with a limit from the signature, and this is none")
            keys += found
        if not keys:
            no(node, "check(…) needs a comparison")
        for key in keys:
            if keys.count(key) > 1:
                no(node, f"this check compares with {key} twice")
        for key, number in self.numbers.items():
            if number.kind and key not in keys:
                no(node, f"this check leaves out {key}. Each check needs every limit of its rule")
        for option in node.keywords:
            if option.arg == "could_grow":
                if len(node.args) > 1:
                    no(node, "could_grow takes a check with one comparison")
                if not is_call(option.value, "Gap"):
                    no(node, "could_grow takes a gap: could_grow=Gap(reason, about)")

    def answer(self, node: ast.Return, emits: bool) -> None:
        """Check one return."""
        if node.value is None:
            no(node, "this path returns no answer")
        if emits and any(is_call(part, "check", "Pass", "Fail") for part in ast.walk(node)):
            no(node, "this rule sends its answers with emit(…), so end it with Done()")
        if is_call(node.value, "Done") and not emits:
            no(node, "Done() says that answers were sent with emit(…), and none were")


def method(value: ast.expr, word: str, *args: ast.expr, **named: ast.expr) -> ast.Call:
    """Write `value.word(…)`."""
    return ast.Call(ast.Attribute(value, word), list(args), [ast.keyword(k, v) for k, v in named.items()])


def expression(text: str) -> ast.expr:
    """Read one expression."""
    return ast.parse(text, mode="eval").body


class Writer(ast.NodeTransformer):
    """Write a checked function as of today."""

    def __init__(self, scope: Scope, numbers: dict[str, Number]) -> None:
        self.scope, self.numbers = scope, numbers
        self.returned: ast.expr | None = None

    def spot(self, node: ast.expr) -> ast.expr:
        """The place of a point."""
        return method(node, "place") if self.scope.kinds.get(str(name(node))) in POINTS else node

    def visit_Return(self, node: ast.Return) -> list[ast.stmt]:
        """The first limit of the signature is returned. The others go before it, in `also(…)`."""
        if is_call(node.value, "Skip", "Done"):
            return [ast.Return(expression("Measured.nothing()"))]
        if isinstance(node.value, ast.Call) and name(node.value.func) == "Gap":
            return [ast.Raise(ast.Call(ast.Name("NoVerdict"), node.value.args, []))]
        extra = [
            ast.Expr(ast.Call(ast.Name("also"), [ast.Constant(key), self.visit(reading)], []))
            for key, reading in (self.readings(node.value)[1:] if is_call(node.value, "check") else [])
        ]
        assert node.value
        self.returned = node.value
        return [*extra, ast.Return(self.visit(node.value))]

    def readings(self, check: ast.expr | None) -> list[tuple[str, ast.expr]]:
        """Each limit with its reading, in the order of the signature."""
        assert isinstance(check, ast.Call)
        found = {}
        for one in check.args:
            pair = [one.left, *one.comparators] if isinstance(one, ast.Compare) else one.args
            left, right = pair
            reading, limit = (right, left) if name(left) in self.scope.limits else (left, right)
            found[self.scope.limits[limit.id]] = reading
        return [(key, found[key]) for key in self.numbers if key in found]

    def visit_Call(self, node: ast.Call) -> ast.expr:
        """Turn one word back."""
        word = name(node.func)
        if word == "check":
            readings = self.readings(node)
            if len(readings) > 1 and node is not self.returned:
                raise NotImplementedError("return a check with several limits, from a helper if it is emitted")
            out: ast.expr = ast.Call(ast.Name("Measured"), [self.visit(readings[0][1])], [])
            return self.places(node, out)
        if word in ("Pass", "Fail"):
            return self.places(node, expression(f"Measured({int(word == 'Fail')})"))
        self.generic_visit(node)
        if word == "distance":
            return method(self.spot(node.args[0]), "distance_to", self.spot(node.args[1]))
        if word in ("height_at", "knows_height"):
            return method(ast.Attribute(node.args[0], "geometry"), word, node.args[1])
        if word == "emit" and node.keywords:
            # Today an answer at a place has to come from a function.
            later = expression("lambda: 0")
            assert isinstance(later, ast.Lambda)
            later.body = node.args[1]
            return ast.Call(node.func, [node.args[0], later, node.keywords[0].value], [])
        node.args = [one for one in node.args if name(one) not in self.scope.limits]
        return node

    def places(self, node: ast.Call, out: ast.expr) -> ast.expr:
        """Pin, show and bound."""
        named = {str(one.arg): one.value for one in node.keywords}
        grow, pin = named.pop("could_grow", None), named.pop("at", None)
        if isinstance(grow, ast.Call):
            out = method(out, "lower_bound", *grow.args)
        if pin:
            out = method(out, "at", self.spot(pin))
        return method(out, "show", **{key: self.spot(value) for key, value in named.items()}) if named else out


def rule_of(tree: ast.Module) -> ast.FunctionDef:
    """The one decorated function."""
    [judge] = [one for one in tree.body if isinstance(one, ast.FunctionDef) and one.decorator_list]
    return judge


def numbers_in(source: str) -> dict[str, Number]:
    """The numbers that the source declares."""
    return read_numbers(rule_of(ast.parse(source)), None)


def translate(source: str, toml: dict[str, Any] | None = None) -> str:
    """Refuse the rule, or give the part from the first constant to the last function in the spelling of today."""
    tree = ast.parse(source)
    judge = rule_of(tree)
    numbers = read_numbers(judge, toml)
    [decorator] = judge.decorator_list
    assert isinstance(decorator, ast.Call)
    check_exceptions(decorator, numbers)
    checker = Checker(tree, judge, numbers)
    checker.run()

    decorator.keywords = [
        one for one in decorator.keywords if one.arg not in ("severity", "trial", "why", "exceptions")
    ]
    declared = []
    for key, number in numbers.items():
        how = ""
        if number.of != "int" and number.kind:
            if number.round_to and (number.round_to.count != 1 or not key.endswith(UNITS[number.round_to.word][0])):
                raise NotImplementedError("today a limit rounds to one unit of its name")
            how = f", {number.of}, exact={number.exact}"
        elif number.of != "int":
            how = f", {number.of}"
        declared.append((key, number, expression(f"{number.kind or 'Input'}({key!r}{how})")))
    limits = [one for _, number, one in declared if number.kind] or [expression("AtMost('max_missing')")]
    others = [*limits[1:], *(one for _, number, one in declared if not number.kind)]
    decorator.keywords.append(ast.keyword("limit", limits[0]))
    if others:
        decorator.keywords.append(ast.keyword("numbers", ast.List(others)))

    settings = {key: number for key, number in numbers.items() if not number.kind}

    class Settings(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.expr:
            if node.id not in settings:
                return node
            of = settings[node.id].of
            return expression(f"setting({node.id!r}{'' if of == 'int' else ', ' + of})")

    for scope in checker.scopes.values():
        function = scope.function
        gone = scope.limits.keys() | (settings.keys() if function is judge else set())
        function.args.args = [arg for arg in function.args.args if arg.arg not in gone]
        function.args.defaults = []
        function.returns = ast.Name("Measured")
        function.body = [Settings().visit(one) for one in function.body]
        function.body = [part for one in function.body for part in as_list(Writer(scope, numbers).visit(one))]
    kept = [one for one in tree.body if not isinstance(one, ast.Import | ast.ImportFrom)]
    if kept and isinstance(kept[0], ast.Expr) and isinstance(kept[0].value, ast.Constant):
        kept = kept[1:]
    return "\n\n\n".join(ast.unparse(ast.fix_missing_locations(one)) for one in kept) + "\n"


def as_list(node: Any) -> list[ast.stmt]:
    """One statement or several."""
    return node if isinstance(node, list) else [node]


if __name__ == "__main__":
    try:
        sys.stdout.write(translate(sys.stdin.read()))
    except Refused as wrong:
        sys.exit(str(wrong))
