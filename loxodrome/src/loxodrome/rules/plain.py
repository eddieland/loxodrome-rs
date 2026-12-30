"""Read numeric rule signatures and check every use before loading trusted examples."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any, NoReturn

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
SIGNS = {ast.LtE: "<=", ast.GtE: ">=", ast.Lt: "<", ast.Gt: ">", ast.Eq: "==", ast.NotEq: "!="}
ANSWERS = ("check", "Pass", "Fail", "Skip", "Gap", "Done")
UNITS = {"mm": "mm", "meters": "m"}


@dataclass(frozen=True)
class Amount:
    """Keep the written number intact until the settings reader checks its token."""

    word: str
    count: int | float
    unit: str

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


@dataclass
class Scope:
    """A function with the limits that it can see, each with the name that the rule declared."""

    function: ast.FunctionDef
    limits: dict[str, str]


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


def literal(node: ast.expr, key: str) -> Any:
    """What is written there. Nothing runs."""
    match node:
        case ast.UnaryOp(ast.USub(), ast.Constant(int() | float() as value)) if not isinstance(value, bool):
            return -value
        case ast.Constant(value):
            return value
        case ast.Call(ast.Name(word), [arg], []) if word in UNITS:
            return amount(node, word, arg, UNITS[word], key)
        case ast.Call(ast.Name(word), [arg, ast.Constant(str() as unit)], []):
            return amount(node, word, arg, unit, key)
        case ast.Tuple(items):
            return tuple(literal(one, key) for one in items)
        case ast.List(items):
            return [literal(one, key) for one in items]
        case ast.Dict(keys, values) if None not in keys:
            pairs = {}
            for k, v in zip(keys, values):
                if not isinstance(k, ast.Constant) or not isinstance(k.value, str) or k.value in pairs:
                    no(node, "use distinct literal string keys")
                pairs[k.value] = literal(v, key)
            return pairs
    no(node, f"{key}: write the number itself, such as mm(1500). The build reads it without running the file")


def amount(node: ast.expr, word: str, arg: ast.expr, unit: str, key: str) -> Amount:
    """Read a signed literal in one named unit."""
    count = literal(arg, key)
    if type(count) not in (int, float):
        no(node, f"{key}: give a number with its unit")
    return Amount(word, count, unit)


def limit_type(hint: ast.expr | None) -> tuple[str | None, str | None]:
    """The kind of a limit and what it holds, or None and a plain type."""
    match hint:
        case ast.Subscript(ast.Name(kind), ast.Name(of)) if kind in KINDS:
            return kind, of
    return None, name(hint)


def check_value(value: Any, number: Number) -> str | None:
    """What is wrong with a number that an exception or a profile gives, or None."""
    if number.round_to and base(value) % number.round_to.count:
        return f"{value} is no multiple of its step {number.round_to}"
    if number.range and not base(number.range[0]) <= base(value) <= base(number.range[1]):
        return f"{value} lies outside its range"
    return None


def read_number(arg: ast.arg, default: ast.expr | None, beside: bool | None) -> Number | None:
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
    if not of or len(default.args) > 1:
        no(arg, f"{key}: give one literal number and its type")
    given: dict[str, Any] = {}
    for option in default.keywords:
        if option.arg not in ("exact", "round_to", "range", "why") or option.arg in given:
            no(option.value, f"{key}: write each of exact, round_to, range and why at most once")
        given[option.arg] = literal(option.value, key)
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
        for one in [value, *(number.range or ())]:
            if one is not None and base(one) % number.round_to.count:
                no(arg, f"{key}: {one} is no multiple of its step {step}, so the rounded reading could never equal it")
        if step.count != 1:
            no(arg, f"{key}: format 3 can round only to one {step.unit}. Use exact=True or a step of one unit")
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
    of = "Length" if value.word in UNITS else value.word
    return number.of == of and key.endswith(suffix(value.unit))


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
        no(arg, f"{key} is a {number.of}, so give the number its unit, such as mm({value})")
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


def read_numbers(judge: ast.FunctionDef, beside: bool | None) -> dict[str, Number]:
    """All limits and settings of the rule, in the order of its signature."""
    if judge.args.kwonlyargs or judge.args.posonlyargs or judge.args.vararg or judge.args.kwarg:
        no(judge, "write the subjects and numbers as ordinary parameters")
    args, defaults = judge.args.args, judge.args.defaults
    padded = [None] * (len(args) - len(defaults)) + defaults
    found = {arg.arg: read_number(arg, default, beside) for arg, default in zip(args, padded)}
    return {key: number for key, number in found.items() if number}


def check_exceptions(call: ast.Call, numbers: dict[str, Number]) -> None:
    """Look at the limits that `When(…, limits=…)` replaces."""
    for option in call.keywords:
        if option.arg != "exceptions" or not isinstance(option.value, ast.List):
            continue
        for when in option.value.elts:
            for one in when.keywords if isinstance(when, ast.Call) else []:
                if one.arg != "limits":
                    continue
                changes = literal(one.value, "exceptions")
                if not isinstance(changes, dict):
                    no(one.value, "write the exception limits as a dictionary")
                for key, value in changes.items():
                    if key not in numbers or not numbers[key].kind:
                        no(one.value, f"an exception names {key}, and the rule declares no such limit")
                    if not matches(key, numbers[key], value):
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
        # Index parents once. Examples can be longer than the rule itself.
        self.up: dict[ast.AST, ast.AST] = {}
        pending: list[ast.AST] = [tree]
        while pending:
            parent = pending.pop()
            for child in ast.iter_child_nodes(parent):
                self.up[child] = parent
                pending.append(child)
        self.used: set[str] = set()
        self.unnumbered: ast.Call | None = None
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
                no(function, f"{function.name} gets different limits from two calls. Use a separate helper for each")
            return
        self.scopes[function.name] = scope = Scope(function, limits)
        nodes = [node for one in function.body for node in ast.walk(one)]
        emits = any(is_call(node, "emit") for node in nodes)
        for node in nodes:
            if isinstance(node, ast.Return):
                self.answer(node, emits)
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                no(node, "write the helper beside the rule")
            if isinstance(node, ast.arg) and node.arg in (limits.keys() | self.numbers.keys()):
                no(node, f"{node.arg} is declared in the signature. Use another name here")
            if isinstance(node, ast.Name):
                self.name(node, scope)
            elif isinstance(node, ast.Call):
                self.call(node, scope)
        if not ends_with_answer(function.body):
            no(function.body[-1], "the rule can end here without an answer. Return one on every path")

    def name(self, node: ast.Name, scope: Scope) -> None:
        """Check one use of a name that may be a limit."""
        key = node.id
        if key in scope.limits or (scope.function is self.judge and key in self.numbers):
            if not isinstance(node.ctx, ast.Load):
                no(node, f"{key} is declared in the signature. Use another name here")
            if key not in scope.limits:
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
            self.context(up, key)
        elif isinstance(up, ast.Call) and name(up.func) in self.helpers and node in up.args:
            self.hand_over(up, node, scope)
        else:
            no(node, f"{key} is a limit. Compare a reading with it inside check(…)")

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
        self.place(compare)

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
        if not inside or len(call.args) != len(helper.args.args) or call.keywords or helper.args.defaults:
            no(call, "pass each helper argument once in order, including its limits")
        self.placement(call)
        self.visit(helper, inside)

    def placement(self, node: ast.Call) -> None:
        """Require a result to go directly to return or to the answer position of emit."""
        parent = self.up[node]
        if isinstance(parent, ast.Return):
            return
        answer: ast.AST = node
        if isinstance(parent, ast.Lambda):
            answer, parent = parent, self.up[parent]
        if isinstance(parent, ast.Call) and name(parent.func) == "emit" and parent.args[1:2] == [answer]:
            if name(node.func) == "check" and len(node.args) > 1:
                no(node, "return a check with several readings from a helper before emitting it")
            return
        no(node, f"this {name(node.func)}(…) is not returned, so nobody sees it")

    @staticmethod
    def reason(node: ast.Call) -> None:
        """Require a nonempty literal reason."""
        match node.args:
            case [ast.Constant(str() as why)] if why.strip():
                return
        no(node, f'{name(node.func)} needs its reason as a text: {name(node.func)}("…")')

    def call(self, node: ast.Call, scope: Scope) -> None:
        """Check one answer."""
        word = name(node.func)
        if word == "check":
            self.check(node, scope)
        if word in ("Skip", "Fail"):
            self.reason(node)
        if word in ("Pass", "Fail"):
            # Still diagnose a misplaced comparison or an unchecked limit first.
            self.unnumbered = self.unnumbered or node
            return
        parent = self.up[node]
        if word == "Gap" and isinstance(parent, ast.keyword) and parent.arg == "could_grow":
            return
        if word == "emit":
            if not isinstance(parent, ast.Expr) or len(node.args) < 2:
                no(node, "write emit(other, answer) on its own line")
            if any(is_call(part, "Pass", "Fail") for part in ast.walk(node.args[1])):
                return
            if (node.keywords or len(node.args) > 2) and not isinstance(node.args[1], ast.Lambda):
                no(node, "format 3 needs a lambda at a station. Write emit(other, lambda: check(…), along=place)")
        if word in ANSWERS:
            self.placement(node)

    def check(self, node: ast.Call, scope: Scope) -> None:
        """Each check holds every limit of the rule once."""
        keys: list[str] = []
        for one in node.args:
            found = []
            for part in ast.walk(one):
                if isinstance(part, ast.Name) and part.id in scope.limits:
                    self.name(part, scope)
                    found.append(scope.limits[part.id])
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
            no(node, "this path returns no answer")
        if emits and not is_call(node.value, "Done", "Gap", "Skip"):
            no(node, "this rule sends its answers with emit(…), so end it with Done()")
        if is_call(node.value, "Done") and not emits:
            no(node, "Done() says that answers were sent with emit(…), and none were")


def read(tree: ast.Module, judge: ast.FunctionDef, decorator: ast.Call, beside: bool | None) -> dict[str, Number]:
    """Check the entire rule before running any of it. A blank side file still counts."""
    if any(item.arg is None for item in decorator.keywords):
        no(decorator, "write the options directly on @rule")
    if any(item.arg in ("limit", "numbers") for item in decorator.keywords):
        no(decorator, "keep the numbers in one place. Remove limit= and numbers= from @rule")
    numbers = read_numbers(judge, beside)
    check_exceptions(decorator, numbers)
    checker = Checker(tree, judge, numbers)
    checker.run()
    if checker.unnumbered:
        no(checker.unnumbered, "format 3 needs a number. Pass and Fail without a number are not supported")
    if not any(one.kind for one in numbers.values()):
        no(judge, "format 3 needs a limit in the signature")
    if name(judge.returns) != "Result" or len(judge.decorator_list) != 1:
        no(judge, "write @rule above a function returning Result")
    _imports(tree, judge, numbers, checker.up)
    for scope in checker.scopes.values():
        for statement in scope.function.body:
            for part in ast.walk(statement):
                if isinstance(part, ast.Return) and not is_call(part.value, *ANSWERS, *checker.scopes):
                    no(part, "return a check, a gap, a skip, Done() or a helper that checks the limits")
    # Format 3 puts the primary first, then additional limits, then inputs.
    return dict(sorted(numbers.items(), key=lambda item: item[1].kind is None))


def declarations(numbers: dict[str, Number]) -> list[ast.Call]:
    """Give the settings reader legacy constructor nodes with their original literal positions."""
    calls = []
    for key, number in numbers.items():
        arg, default = number.arg, number.default
        args: list[ast.expr] = [ast.copy_location(ast.Constant(key), arg)]
        if number.of != "int":
            args.append(ast.copy_location(ast.Name(number.of, ast.Load()), arg))
        options = []
        if number.kind and number.of != "int":
            options.append(ast.keyword("exact", ast.copy_location(ast.Constant(number.exact), arg)))
        if default.args:
            options.append(ast.keyword("value", _bare(default.args[0])))
        for item in default.keywords:
            if item.arg == "why":
                options.append(item)
            elif item.arg == "range" and isinstance(item.value, ast.Tuple):
                values = [_bare(v) for v in item.value.elts]
                options.append(ast.keyword("range", ast.copy_location(ast.Tuple(values, ast.Load()), item.value)))
        call = ast.Call(ast.Name(number.kind or "Input", ast.Load()), args, options)
        calls.append(ast.fix_missing_locations(ast.copy_location(call, arg)))
    return calls


def _bare(value: ast.expr) -> ast.expr:
    # read_number has checked the constructor, unit and arity. Keep the
    # original token so a fractional decimal cannot disappear in a float.
    return value.args[0] if isinstance(value, ast.Call) else value


def _imports(
    tree: ast.Module, judge: ast.FunctionDef, numbers: dict[str, Number], parents: dict[ast.AST, ast.AST]
) -> None:
    """Only lower direct imports whose names still mean what the author wrote."""
    reserved = {
        "rule",
        "limit",
        "setting",
        "Result",
        "Checked",
        "emit",
        "distance",
        "height_at",
        "knows_height",
        "When",
        "Length",
        *UNITS,
        *KINDS,
        *WORDS,
        *ANSWERS,
    }
    direct: set[str] = set()
    for statement in tree.body:
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            for item in statement.names:
                key = item.asname or item.name
                if key == "*":
                    no(statement, "name the imports of a plain check")
                if key in reserved:
                    if (
                        not isinstance(statement, ast.ImportFrom)
                        or statement.module != "loxodrome.rules"
                        or statement.level
                        or item.asname
                        or key in direct
                        or statement.lineno > judge.lineno
                    ):
                        no(statement, f"write from loxodrome.rules import {key} above @rule, without an alias")
                    direct.add(key)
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
