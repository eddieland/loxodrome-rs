"""Read either authoring form without importing a rule. Only the engine interprets the settings."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from dataclasses import KW_ONLY, dataclass, field
from pathlib import Path
from typing import Any, Literal

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError

Severity = Literal["info", "warning", "error"]
Timing = Literal["instant", "debounced", "on demand", "batch"]
Place = dict[str, str | bool]
OPTIONS = ("severity", "trial", "when")
FIELDS = ("value", "range", "why")
EXCEPTION = {"where", "any", "severity", "why", "off"}
CONSTRUCTORS = {"AtMost", "AtLeast", "Above", "Below", "Band", "Input"}


@dataclass(frozen=True)
class Shared:
    """Take a number, its range and its reason from the schema."""

    name: str


@dataclass(frozen=True)
class When:
    """Match all the given properties or any one of several places."""

    where: Place | None = None
    _: KW_ONLY
    any_of: list[Place] | None = None
    limits: dict[str, int] | None = None
    off: bool | None = None
    severity: Severity | None = None
    why: str | None = None


def snapshot(value: object) -> str:
    """Freeze the arguments now. Python considers True, 1 and 1.0 equal."""
    if type(value) in (str, bool, int, float, type(None)):
        return repr(value)
    if type(value) in (Shared, When):
        return type(value).__name__ + snapshot(vars(value))
    if type(value) is dict:
        return "{" + ", ".join(f"{snapshot(k)}: {snapshot(v)}" for k, v in value.items()) + "}"
    if type(value) is tuple or type(value) is list:
        return type(value).__name__ + "(" + ", ".join(map(snapshot, value)) + ")"
    return f"<{type(value).__name__}>"


@dataclass
class Settings:
    """Engine input and the original locations for diagnostics, explain and find."""

    path: Path
    text: str = ""
    code: bytes | None = None
    locations: dict[str, int] = field(default_factory=dict)
    lines: list[int] = field(default_factory=list)
    expected: dict[str, tuple[int, str]] = field(default_factory=dict)

    def expect(self, key: str, line: int, value: object) -> None:
        """Remember the source value and its location until import."""
        self.expected[key] = line, snapshot(value)

    def compare(self, received: dict[str, str]) -> None:
        """Check every source argument against the values captured by @rule."""
        for key in dict.fromkeys((*self.expected, *received)):
            line, written = self.expected.get(key, (self.lines[0], "<absent>"))
            actual = received.get(key, "<absent>")
            if written != actual:
                raise SchemaError(
                    f"{self.path}:{line}: {key} is {written} in the source but @rule received {actual}. "
                    "Write the literal directly in the decorator."
                )
        self.expected.clear()

    def fill(self, layout: str, said: str) -> str:
        """Fill a declaration and point back to the author's source on failure."""
        if self.expected:
            raise SchemaError(f"{self.path}:{self.lines[0]}: load the rule to compare its settings before use")
        try:
            return core.fill_settings(layout, said, self.text)
        except ValueError as wrong:
            message = str(wrong)
            source = self.path.with_suffix(".py")
            if not self.lines and (self.path.is_file() or not source.is_file()):
                raise SchemaError(f"{self.path}: {message}") from None
            # The engine supplies a file template. For Python show the decorator first.
            message, template, _ = message.partition(" The smallest file is")
            if template:
                message += ' Set value=… and why="…" on the limit and severity="warning" on @rule.'
            if not self.lines:
                raise SchemaError(f"{source}: {message} Or use {self.path}.") from None
            # A severity in a When can differ from the default.
            keys = re.findall(r'"[^"]+"', message)[-1:] if message.startswith("`severity`") else []
            keys += re.findall(r"[\w.-]+", message)
            line = next((self.locations[k] for k in keys if k in self.locations), self.lines[0])
            raise SchemaError(f"{self.path}:{line}: {message}") from None


def _toml(value: object) -> str:
    if isinstance(value, (tuple, list)):
        return "[" + ", ".join(map(_toml, value)) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{_toml(k)} = {_toml(v)}" for k, v in value.items()) + " }"
    if type(value) in (int, str, bool):
        return json.dumps(value, ensure_ascii=False).replace("\x7f", r"\u007f")
    raise ValueError("use strings, booleans and integers")


def _decorator(tree: ast.Module) -> ast.Call | None:
    """The direct @rule call. Legacy declarations need no rewriting."""
    calls = [
        c
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        for c in node.decorator_list
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == "rule"
    ]
    return calls[0] if len(calls) == 1 else None


def _limits(tree: ast.Module, call: ast.Call) -> list[ast.Call]:
    """Direct constructors in declaration order, starting with the primary limit."""
    # A user-defined limit can take its own unrelated value= keyword.
    imported = {
        alias.name
        for stmt in tree.body
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "loxodrome.rules" and not stmt.level
        for alias in stmt.names
        if not alias.asname and alias.name in CONSTRUCTORS
    }
    args = {k.arg: k.value for k in call.keywords}
    first, extra = args.get("limit"), args.get("numbers", ast.List(elts=[]))
    if isinstance(first, ast.Call) and isinstance(extra, (ast.List, ast.Tuple)):
        numbers = [first, *(n for n in extra.elts if isinstance(n, ast.Call))]
        if len(numbers) == 1 + len(extra.elts) and all(
            isinstance(n.func, ast.Name) and n.func.id in imported for n in numbers
        ):
            return numbers
    return []


def read(file: Path, source: bytes | None = None) -> Settings:
    """Use a file or an inline declaration, never both, even for an empty file."""
    beside = file.with_suffix(".toml")
    # Only the actual decorator knows whether a custom limit's value= belongs to us.
    if beside.is_file():
        return Settings(beside, beside.read_text(encoding="utf-8"))
    if file.suffix == ".py" and file.is_file():
        source = file.read_bytes() if source is None else source
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            raise SchemaError(f"{file}:{error.lineno}: {error.msg}") from None
        if call := _decorator(tree):
            numbers = _limits(tree, call)
            args = [k for k in call.keywords if k.arg in (*OPTIONS, "exceptions")]
            args += [k for n in numbers for k in n.keywords if (k.arg or "").removeprefix("upper_") in FIELDS]
            if args:
                if beside.exists() or beside.is_symlink():
                    raise SchemaError(f"{file}:{args[0].lineno} and {beside} both supply settings. Keep one.")
                return _inline(file, source, tree, call, numbers)
    return Settings(beside)


def _constants(tree: ast.Module, before: int) -> dict[str, ast.expr]:
    """Allow one direct binding. A list or dict must never escape to another reader."""
    bound: Counter[str] = Counter()
    reads: Counter[str] = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            (reads if isinstance(node.ctx, ast.Load) else bound)[node.id] += 1
        elif isinstance(node, ast.alias):
            bound[node.asname or node.name.split(".")[0]] += 1
        elif isinstance(
            node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar)
        ):
            if node.name:
                bound[node.name] += 1
        elif isinstance(node, ast.MatchMapping) and node.rest:
            bound[node.rest] += 1
    constants = {}
    for stmt in tree.body:
        if stmt.lineno >= before or "*" in bound:
            break
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value:
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if len(targets) != 1 or not isinstance(name := targets[0], ast.Name) or bound[name.id] != 1:
                continue
            # A measurement may read the same integer. Watch rebuilds on changes to it.
            if reads[name.id] == 1 or isinstance(stmt.value, (ast.Constant, ast.UnaryOp)):
                constants[name.id] = stmt.value
    return constants


def _inline(file: Path, source: bytes, tree: ast.Module, call: ast.Call, numbers: list[ast.Call]) -> Settings:
    """Translate literal settings to the engine's settings text."""
    result = Settings(file)
    if not numbers or any(k.arg is None for c in [call, *numbers] for k in c.keywords):
        raise SchemaError(f"{file}:{call.lineno}: declare limits and settings directly in @rule")
    constants = _constants(tree, call.lineno)

    def literal(arg: ast.expr) -> Any:
        expr = constants.get(arg.id, arg) if isinstance(arg, ast.Name) else arg
        try:
            for part in ast.walk(expr):
                if isinstance(part, ast.Dict):
                    keys = [ast.literal_eval(k) for k in part.keys if k]
                    if len(set(keys)) != len(part.keys) or not all(isinstance(k, str) for k in keys):
                        raise SchemaError(f"{file}:{arg.lineno}: use distinct literal string keys")
                    for key, node in zip(keys, part.keys):
                        result.locations.setdefault(key, node.lineno if node else part.lineno)
            value = ast.literal_eval(expr)
            if isinstance(value, float):
                raise SchemaError(
                    f"{file}:{arg.lineno}: got {value!r}. Give a whole number or a quantity in whole units"
                )
            _toml(value)
            return value
        except (ValueError, TypeError):
            raise SchemaError(
                f"{file}:{arg.lineno}: use a literal here or assign it once at module level above @rule"
            ) from None

    def emit(line: int, text: str) -> None:
        result.lines.append(line)
        result.text += text + "\n"

    for key in call.keywords:
        if key.arg in OPTIONS:
            option = literal(key.value)
            result.expect(str(key.arg), key.value.lineno, option)
            rendered = _toml(option)
            result.locations[str(key.arg)] = key.lineno
            if key.arg == "severity":
                result.locations[rendered] = key.value.lineno
            emit(key.lineno, f"{key.arg} = {rendered}")
        if key.arg == "exceptions":
            if not isinstance(key.value, ast.List):
                raise SchemaError(f"{file}:{key.lineno}: give a list of When(...)")
            emit(key.lineno, "except = [")
            result.expect("exceptions", key.lineno, len(key.value.elts))
            for j, item in enumerate(key.value.elts):
                if not isinstance(item, ast.Call) or not isinstance(item.func, ast.Name) or item.func.id != "When":
                    raise SchemaError(f"{file}:{item.lineno}: write When(...) in exceptions")
                try:
                    change = When(
                        *(literal(a) for a in item.args), **{str(k.arg): literal(k.value) for k in item.keywords}
                    )
                    result.expect(f"exceptions[{j}]", item.lineno, change)
                    fields = {k: v for k, v in vars(change).items() if v is not None and k != "limits"}
                    if "any_of" in fields:
                        fields["any"] = fields.pop("any_of")
                    for option in item.keywords:
                        if option.arg == "severity":
                            result.locations.setdefault(_toml(change.severity), option.lineno)
                    if change.limits is not None:
                        if not isinstance(change.limits, dict) or EXCEPTION.intersection(change.limits):
                            raise ValueError("use limits={name: value} only for limit overrides")
                        fields.update(change.limits)
                    emit(item.lineno, _toml(fields) + ",")
                except (TypeError, ValueError) as error:
                    raise SchemaError(f"{file}:{item.lineno}: {error}") from None
            emit(key.lineno, "]")

    edits: list[tuple[int, int, int | None]] = []
    for i, number in enumerate(numbers):
        path = "limit" if i == 0 else f"numbers[{i - 1}]"
        args = {k.arg: k.value for k in number.keywords}
        for index, prefix in enumerate(("", "upper_")):
            fields = {k: args[prefix + k] for k in FIELDS if prefix + k in args}
            if index and not fields and not (isinstance(number.func, ast.Name) and number.func.id == "Band"):
                continue
            token = number.args[index] if index < len(number.args) else args.get("upper" if index else "name")
            if not token or not isinstance(name := literal(token), str):
                raise SchemaError(f"{file}:{number.lineno}: give a literal limit name")
            result.expect(path + (".upper" if index else ".name"), token.lineno, name)
            if index and not fields:
                continue
            result.locations[name] = token.lineno
            values: dict[str, Any] = {}
            for k, arg in fields.items():
                result.locations.setdefault(k, arg.lineno)
                if (
                    k == "value"
                    and isinstance(arg, ast.Call)
                    and isinstance(arg.func, ast.Name)
                    and arg.func.id == "Shared"
                ):
                    if len(arg.args) != 1 or arg.keywords or not isinstance(shared := literal(arg.args[0]), str):
                        raise SchemaError(f"{file}:{arg.lineno}: use Shared(name)")
                    result.locations[shared] = arg.lineno
                    values[k] = shared
                    result.expect(f"{path}.{prefix}{k}", arg.lineno, Shared(shared))
                else:
                    values[k] = literal(arg)
                    result.expect(f"{path}.{prefix}{k}", arg.lineno, values[k])
                    if k == "value":
                        if type(values[k]) is not int:
                            raise SchemaError(f"{file}:{arg.lineno}: give an integer or Shared(name)")
                        if not isinstance(arg, ast.Name) and arg.lineno == arg.end_lineno:
                            edits.append((arg.lineno - 1, arg.col_offset, arg.end_col_offset))
                if not i and not index:
                    emit(arg.lineno, f"{_toml(name) if k == 'value' else k} = {_toml(values[k])}")
            if i or index:
                extra = values["value"] if len(values) == 1 and isinstance(values.get("value"), str) else values
                emit(fields.get("value", token).lineno, f"numbers.{_toml(name)} = {_toml(extra)}")
    # Python also accepts e.g. 0x1. Only plain decimal edits can skip the guest compiler.
    code = source.splitlines(True)
    for row, start, end in sorted(edits, reverse=True):
        if code[row][start:end].isdigit():
            code[row] = code[row][:start] + b"?" + code[row][end:]
    result.code = b"".join(code)
    return result
