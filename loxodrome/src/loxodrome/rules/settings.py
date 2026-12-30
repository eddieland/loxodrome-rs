"""Read either authoring form without importing a rule. Only the engine interprets the settings."""

from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter
from dataclasses import KW_ONLY, dataclass, field
from decimal import Decimal, InvalidOperation
from importlib import import_module
from pathlib import Path
from typing import Any, Literal

from loxodrome.rules import core, plain
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.quantities import Length, Quantity

tomllib = import_module("tomllib" if sys.version_info >= (3, 11) else "tomli")

Severity = Literal["info", "warning", "error"]
Timing = Literal["instant", "debounced", "on demand", "batch"]
Place = dict[str, str | bool]
OPTIONS = ("severity", "trial", "when")
FIELDS = ("value", "range", "why")
EXCEPTION = {"where", "any", "severity", "why", "off"}
CONSTRUCTORS = {"AtMost", "AtLeast", "Above", "Below", "Band", "Input"}


@dataclass(frozen=True)
class When:
    """Match all the given properties or any one of several places."""

    where: Place | None = None
    _: KW_ONLY
    any_of: list[Place] | None = None
    limits: dict[str, float | Quantity] | None = None
    off: bool | None = None
    severity: Severity | None = None
    why: str | None = None


@dataclass(frozen=True)
class _Millimetres:
    count: int


def snapshot(values: dict[str, Any], units: dict[str, Any] | None = None) -> dict[str, str]:
    """Freeze each setting at decoration, including the units and the distinction between True and 1."""
    result: dict[str, str] = {}

    def visit(path: str, value: Any) -> None:
        if type(value) is When:
            result[path] = "When"
            for name, item in vars(value).items():
                if item is not None:
                    visit(f"{path}.{name}", item)
        elif type(value) in (dict, list, tuple):
            # Keep an empty container distinct from an absent one. Compare additions at the leaf.
            result[path] = type(value).__name__
            entries = value.items() if type(value) is dict else enumerate(value)
            for key, item in entries:
                visit(f"{path}[{key!r}]", item)
        elif type(value) is _Millimetres:
            result[path] = f"{value.count * 1000} um"
        elif isinstance(value, plain.Amount) and units is not None:
            # Only a verified, literal exception can reach here. Compare it
            # in base units with what the decorator actually received.
            kind = Length if value.word in plain.UNITS else units[value.word]
            visit(path, kind(value.count, value.unit))
        elif type(value) is Length:
            base = value._base
            result[path] = f"{int(base) if float(base).is_integer() else base} um"
        elif isinstance(value, Quantity):
            result[path] = f"{type(value).__name__}({value._base!r})"
        elif type(value) in (int, bool, str, float, type(None)):
            result[path] = repr(value)
        else:
            result[path] = f"<{type(value).__name__}>"

    for key, value in values.items():
        visit(key, value)
    return result


@dataclass
class Settings:
    """Engine input and the original locations for diagnostics, explain and find."""

    path: Path
    text: str = ""
    expected: dict[str, Any] = field(default_factory=dict)
    locations: dict[str, int] = field(default_factory=dict)
    lines: list[int] = field(default_factory=list)
    signature: dict[str, plain.Number] = field(default_factory=dict)
    subjects: tuple[str, ...] = ()
    digest: str | None = None
    tree: ast.Module | None = None

    def compare(self, received: dict[str, str], units: dict[str, Any] | None = None) -> None:
        """Require the same settings before publishing or reusing a module."""
        written = snapshot(self.expected, units)
        for key in dict.fromkeys((*written, *received)):
            before, after = written.get(key, "<absent>"), received.get(key, "<absent>")
            if before != after:
                parent = key.rpartition("[" if key.endswith("]") else ".")[0]
                line = self.locations.get(key, self.locations.get(parent, self.lines[0]))
                raise SchemaError(f"{self.path}:{line}: {key} is {before} in the source but @rule received {after}.")
        self.expected.clear()

    def check_profile(self, profile: str, rule: str, version: int) -> None:
        """Use the author's units for the two source-specific profile diagnostics."""
        if not profile or not self.signature:
            return
        try:
            section = tomllib.loads(profile).get(rule)
        except tomllib.TOMLDecodeError:
            return  # The engine diagnoses the file, including malformed profiles.
        if not isinstance(section, dict) or section.get("version") != version:
            return
        for key, count in section.items():
            if key in ("version", "severity", "why", "trial", "except"):
                continue
            if key not in self.signature:
                raise SchemaError(f"the profile names {key}, and the rule declares no such number")
            number = self.signature[key]
            if not isinstance(count, (int, float)) or isinstance(count, bool):
                continue
            unit = number.value or number.round_to
            value = plain.Amount(unit.word, count, unit.unit) if isinstance(unit, plain.Amount) else count
            if error := plain.check_value(value, number):
                raise SchemaError(f"the profile for {key}: {error}")

    def fill(self, layout: str, said: str, *, from_source: bool = False) -> str:
        """Fill a declaration and point back to the author's source on failure."""
        if self.expected:
            raise SchemaError(f"{self.path}:{self.lines[0]}: load the rule to compare its settings before use")
        try:
            # Watch also reapplies settings to an already compiled section.
            fill = core.source_rule if from_source else core.fill_settings
            return fill(layout, said, self.text)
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
    if isinstance(value, plain.Amount):
        return _toml(value.count)
    if type(value) is _Millimetres:
        return str(value.count)
    if isinstance(value, (tuple, list)):
        return "[" + ", ".join(map(_toml, value)) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{_toml(k)} = {_toml(v)}" for k, v in value.items()) + " }"
    if type(value) in (int, float, str, bool):
        return json.dumps(value, ensure_ascii=False).replace("\x7f", r"\u007f")
    raise ValueError("use strings, booleans and integers")


def _decorator(tree: ast.Module, imports: dict[str, ast.alias]) -> ast.Call | None:
    """The direct @rule call. Legacy declarations need no rewriting."""
    decorators = {"rule"} | {name for name, item in imports.items() if item.name == "rule"}
    calls = [
        c
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        for c in node.decorator_list
        if isinstance(c, ast.Call)
        and (
            (isinstance(c.func, ast.Name) and c.func.id in decorators)
            or (isinstance(c.func, ast.Attribute) and c.func.attr == "rule")
        )
    ]
    return calls[0] if len(calls) == 1 else None


def _check_imports(file: Path, tree: ast.Module, call: ast.Call, imports: dict[str, ast.alias]) -> None:
    """Check the import spelling. Python supplies the actual values."""
    bound = Counter(
        item.asname or item.name.split(".")[0]
        for stmt in tree.body
        if isinstance(stmt, (ast.Import, ast.ImportFrom))
        for item in stmt.names
    )
    direct = {
        name for name, item in imports.items() if not item.asname and item.lineno < call.lineno and bound[name] == 1
    }
    syntax = CONSTRUCTORS | {"Length", "mm", "When", "rule"}
    parts = [k.value for k in call.keywords if k.arg in ("limit", "numbers", "exceptions")]
    for part in [*parts, call.func]:
        for use in ast.walk(part):
            if not isinstance(use, (ast.Name, ast.Attribute)):
                continue
            written = use.id if isinstance(use, ast.Name) else use.attr
            name = written if written in syntax or written not in imports else imports[written].name
            if name in syntax and (not isinstance(use, ast.Name) or written not in direct or "*" in bound):
                raise SchemaError(
                    f"{file}:{use.lineno}: write `from loxodrome.rules import {name}` above @rule. "
                    f"Remove aliases, star imports and other imports for {name}."
                )


def _limits(call: ast.Call) -> list[ast.Call]:
    """Direct constructors in declaration order, starting with the primary limit."""
    args = {k.arg: k.value for k in call.keywords}
    first, extra = args.get("limit"), args.get("numbers", ast.List(elts=[]))
    if isinstance(first, ast.Call) and isinstance(extra, (ast.List, ast.Tuple)):
        numbers = [first, *(n for n in extra.elts if isinstance(n, ast.Call))]
        if len(numbers) == 1 + len(extra.elts):
            return numbers
    return []


def _whole(file: Path, code: list[bytes], arg: ast.Constant) -> float:
    assert isinstance(arg.value, float)
    # The AST may already have lost a fraction. Check the token before
    # serialising its value into TOML or accepting it inside mm(...).
    digits = code[arg.lineno - 1][arg.col_offset : arg.end_col_offset].decode("ascii")
    try:
        if abs(arg.value) < 2**53 and arg.value.is_integer() and Decimal(digits) == int(arg.value):
            return arg.value
    except InvalidOperation:
        pass
    raise SchemaError(
        f"{file}:{arg.lineno}: got {digits}. Give a whole number or a quantity in whole units with magnitude below 2^53"
    )


def read(file: Path, source: bytes | None = None) -> Settings:
    """Use a file or an inline declaration, never both, even for an empty file."""
    beside = file.with_suffix(".toml")
    # Only the actual decorator knows whether a custom limit's value= belongs to us.
    side = Settings(beside, beside.read_text(encoding="utf-8")) if beside.is_file() else None
    if file.suffix == ".py" and file.is_file():
        source = file.read_bytes() if source is None else source
        if side and b"Result" not in source and b"limit(" not in source:
            return side
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            raise SchemaError(f"{file}:{error.lineno}: {error.msg}") from None
        imports = {
            item.asname or item.name: item
            for stmt in tree.body
            if isinstance(stmt, ast.ImportFrom) and stmt.module == "loxodrome.rules" and not stmt.level
            for item in stmt.names
        }
        if call := _decorator(tree, imports):
            judge = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and call in n.decorator_list)
            result_type = imports.get(plain.name(judge.returns) or "")
            if (result_type and result_type.name == "Result") or any(
                plain.is_call(v, "limit") for v in judge.args.defaults
            ):
                try:
                    signature = plain.read(tree, judge, call, None if side is None else bool(side.text.strip()))
                except plain.Refused as error:
                    raise SchemaError(f"{file}:{str(error).removeprefix('line ')}") from None
                # Settings stores the comparison mode as a bit. Verify the raw
                # step token before it disappears, also for TOML-backed limits.
                code = source.splitlines(True)
                for number in signature.values():
                    for node in ast.walk(number.default):
                        if isinstance(node, ast.Constant) and isinstance(node.value, float):
                            _whole(file, code, node)
                if side:
                    try:
                        fields = tomllib.loads(side.text)
                    except tomllib.TOMLDecodeError as wrong:
                        raise SchemaError(f"{beside}: {wrong}") from None
                    for i, (key, number) in enumerate(signature.items()):
                        table = fields.get("numbers", {}) if i else fields
                        if isinstance(table, dict) and key not in table:
                            raise SchemaError(
                                f"{file}:{number.arg.lineno}: {key} has no number, here or in a .toml file"
                            )
                    if any(item.arg in (*OPTIONS, "exceptions") for item in call.keywords):
                        raise SchemaError(f"{file}:{call.lineno} and {beside} both supply settings. Keep one.")
                    result = side
                else:
                    _check_imports(file, tree, call, imports)
                    result = _inline(file, source, call, plain.declarations(signature), signature)
                    # Numeric arguments come only from this source pass. Compare
                    # separately what Python received on the decorator.
                    result.expected = {k: v for k, v in result.expected.items() if k in (*OPTIONS, "exceptions")}
                result.subjects = tuple(
                    arg.annotation.id
                    for arg in judge.args.args
                    if arg.arg not in signature and isinstance(arg.annotation, ast.Name)
                )
                result.signature = signature
                result.digest = core.digest(source)
                result.tree = tree
                return result
            if side:
                return side
            numbers = _limits(call)
            args = [k for k in call.keywords if k.arg in (*OPTIONS, "exceptions")]
            args += [k for n in numbers for k in n.keywords if (k.arg or "").removeprefix("upper_") in FIELDS]
            if args:
                if beside.exists() or beside.is_symlink():
                    raise SchemaError(f"{file}:{args[0].lineno} and {beside} both supply settings. Keep one.")
                _check_imports(file, tree, call, imports)
                return _inline(file, source, call, numbers)
    return side or Settings(beside)


def _inline(
    file: Path, source: bytes, call: ast.Call, numbers: list[ast.Call], signature: dict[str, plain.Number] | None = None
) -> Settings:
    """Translate literal settings to the engine's settings text."""
    result = Settings(file)
    millimetres = set[str]()

    def refused(line: int) -> SchemaError:
        return SchemaError(
            f"{file}:{line}: write the literal value here or use a shared number in {file.with_suffix('.toml')}"
        )

    code = source.splitlines(True)
    for node in ast.walk(call):
        if isinstance(node, ast.Starred) or (isinstance(node, ast.keyword) and node.arg is None):
            raise refused(node.lineno)
        if isinstance(node, ast.Constant) and type(node.value) is int:
            # The AST stores 0x1 and 1 alike. The guest compiler takes decimal integers.
            if code[node.lineno - 1][node.col_offset : node.col_offset + 2].lower() in (b"0x", b"0o", b"0b"):
                raise refused(node.lineno)
    if not numbers or any(not isinstance(n.func, ast.Name) or n.func.id not in CONSTRUCTORS for n in numbers):
        raise refused(call.lineno)

    def literal(arg: ast.expr, name: str = "", path: str = "") -> Any:
        if path:
            result.locations[path] = arg.lineno
        if isinstance(arg, ast.Constant) and type(arg.value) in (str, int, bool):
            return arg.value
        if isinstance(arg, ast.UnaryOp) and isinstance(arg.op, ast.USub) and isinstance(arg.operand, ast.Constant):
            if type(arg.operand.value) in (int, float):
                return -literal(arg.operand)
        if isinstance(arg, ast.Constant) and isinstance(arg.value, float):
            return _whole(file, code, arg)
        if isinstance(arg, (ast.Tuple, ast.List)):
            parts = [literal(item, name, f"{path}[{i}]") for i, item in enumerate(arg.elts)]
            return tuple(parts) if isinstance(arg, ast.Tuple) else parts
        if isinstance(arg, ast.Dict):
            items = {}
            for token, value in zip(arg.keys, arg.values):
                if token is None:
                    raise refused(value.lineno)
                key = literal(token)
                if not isinstance(key, str) or key in items:
                    raise SchemaError(f"{file}:{token.lineno}: use distinct literal string keys")
                result.locations.setdefault(key, token.lineno)
                items[key] = literal(value, key, f"{path}[{key!r}]")
            return items
        if signature and name in signature and isinstance(arg, ast.Call) and ".limits[" in path:
            # The signature reader has checked the unit, range and step.
            literal(arg.args[0])
            return plain.literal(arg, name)
        if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id == "mm":
            if name in millimetres and len(arg.args) == 1 and not arg.keywords:
                count = literal(arg.args[0])
                if type(count) in (int, float):
                    return _Millimetres(int(count))
        raise refused(arg.lineno)

    def emit(line: int, text: str) -> None:
        result.lines.append(line)
        result.text += text + "\n"

    for i, number in enumerate(numbers):
        path = "limit" if i == 0 else f"numbers[{i - 1}]"
        result.locations[path] = number.lineno
        result.expected[path] = ast.unparse(number.func)
        args = {k.arg: k.value for k in number.keywords}
        ends = 2 if isinstance(number.func, ast.Name) and number.func.id == "Band" else 1
        unit = number.args[ends] if len(number.args) > ends else args.get("of")
        if unit is not None and not (isinstance(unit, ast.Constant) and unit.value is None):
            result.locations[path + ".of"] = unit.lineno
            result.expected[path + ".of"] = ast.unparse(unit)
        if "exact" in args:
            result.expected[path + ".exact"] = literal(args["exact"], path=path + ".exact")
        for index, prefix in enumerate(("", "upper_")):
            fields = {k: args[prefix + k] for k in FIELDS if prefix + k in args}
            if index and not fields and ends == 1:
                continue
            token = number.args[index] if index < len(number.args) else args.get("upper" if index else "name")
            if not token or not isinstance(name := literal(token), str):
                raise SchemaError(f"{file}:{number.lineno}: give a literal limit name")
            field = path + (".upper" if index else ".name")
            result.locations[field] = token.lineno
            result.expected[field] = name
            if name.endswith("_mm") and isinstance(unit, ast.Name) and unit.id == "Length":
                millimetres.add(name)
            if index and not fields:
                continue
            result.locations[name] = token.lineno
            values: dict[str, Any] = {}
            for k, arg in fields.items():
                result.locations.setdefault(k, arg.lineno)
                field = f"{path}.{prefix}{k}"
                result.expected[field] = values[k] = literal(arg, name if k != "why" else "", field)
                if k == "value" and type(values[k]) not in (int, float, _Millimetres):
                    raise refused(arg.lineno)
                if not i and not index:
                    emit(arg.lineno, f"{_toml(name) if k == 'value' else k} = {_toml(values[k])}")
            if i or index:
                line = fields.get("value", number).lineno
                emit(line, f"numbers.{_toml(name)} = {_toml(values)}")

    for key in call.keywords:
        if key.arg in OPTIONS:
            result.expected[str(key.arg)] = option = literal(key.value, path=str(key.arg))
            rendered = _toml(option)
            result.locations[str(key.arg)] = key.lineno
            if key.arg == "severity":
                result.locations[rendered] = key.value.lineno
            emit(key.lineno, f"{key.arg} = {rendered}")
        if key.arg == "exceptions":
            if not isinstance(key.value, ast.List):
                raise refused(key.value.lineno)
            emit(key.lineno, "except = [")
            changes: list[When] = []
            result.expected["exceptions"] = changes
            result.locations["exceptions"] = key.lineno
            for j, item in enumerate(key.value.elts):
                path = f"exceptions[{j}]"
                result.locations[path] = item.lineno
                if not isinstance(item, ast.Call) or not isinstance(item.func, ast.Name) or item.func.id != "When":
                    raise refused(item.lineno)
                if any(k.arg is None for k in item.keywords):
                    raise refused(item.lineno)
                try:
                    change = When(
                        *(literal(a, path=path + ".where") for a in item.args),
                        **{str(k.arg): literal(k.value, path=f"{path}.{k.arg}") for k in item.keywords},
                    )
                    changes.append(change)
                    override = {k: v for k, v in vars(change).items() if v is not None and k != "limits"}
                    if "any_of" in override:
                        override["any"] = override.pop("any_of")
                    for option in item.keywords:
                        if option.arg == "severity":
                            result.locations.setdefault(_toml(change.severity), option.lineno)
                    if change.limits is not None:
                        if not isinstance(change.limits, dict) or EXCEPTION.intersection(change.limits):
                            raise ValueError("use limits={name: value} only for limit overrides")
                        override.update(change.limits)
                    emit(item.lineno, _toml(override) + ",")
                except (TypeError, ValueError) as error:
                    raise SchemaError(f"{file}:{item.lineno}: {error}") from None
            emit(key.lineno, "]")

    return result
