"""Read either authoring form without importing a rule. Only the engine interprets the settings."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import KW_ONLY, dataclass, field
from pathlib import Path
from typing import Any, Literal

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.quantities import Length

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
    limits: dict[str, int | Length] | None = None
    off: bool | None = None
    severity: Severity | None = None
    why: str | None = None


@dataclass
class Settings:
    """Engine input and the original locations for diagnostics, explain and find."""

    path: Path
    text: str = ""
    code: bytes | None = None
    locations: dict[str, int] = field(default_factory=dict)
    lines: list[int] = field(default_factory=list)

    def fill(self, layout: str, said: str) -> str:
        """Fill a declaration and point back to the author's source on failure."""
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


def _decorator(tree: ast.Module, aliases: dict[str, str]) -> ast.Call | None:
    """The direct @rule call. Legacy declarations need no rewriting."""
    calls = [
        c
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        for c in node.decorator_list
        if isinstance(c, ast.Call)
        and (
            (isinstance(c.func, ast.Name) and (c.func.id == "rule" or aliases.get(c.func.id) == "rule"))
            or (isinstance(c.func, ast.Attribute) and c.func.attr == "rule")
        )
    ]
    return calls[0] if len(calls) == 1 else None


def _check_imports(file: Path, tree: ast.Module, call: ast.Call, aliases: dict[str, str]) -> None:
    """Recognise only direct imports that have no competing module binding."""
    direct: set[str] = set()
    other: set[str] = set()
    pending: list[ast.AST] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "loxodrome.rules" and not stmt.level:
            for item in stmt.names:
                if item.asname or item.name in direct or item.name == "*" or stmt.lineno >= call.lineno:
                    other.add(item.asname or item.name)
                else:
                    direct.add(item.name)
        else:
            pending.append(stmt)

    while pending:
        node = pending.pop()
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            other.add(node.name)
            # Defaults and decorators run outside the local body.
            pending.extend(n for n in ast.iter_child_nodes(node) if not isinstance(n, ast.stmt))
            continue
        if isinstance(node, ast.Lambda):
            pending.append(node.args)
            continue
        if isinstance(node, ast.comprehension):
            pending.extend([node.iter, *node.ifs])
            continue
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            other.add(node.id)
        elif isinstance(node, ast.alias):
            other.add(node.asname or node.name.split(".")[0])
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            other.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            other.add(node.rest)
        pending.extend(ast.iter_child_nodes(node))

    syntax = CONSTRUCTORS | {"Length", "mm", "When", "rule"}
    parts = [k.value for k in call.keywords if k.arg in ("limit", "numbers", "exceptions")]
    for part in [*parts, call.func]:
        for use in ast.walk(part):
            if not isinstance(use, (ast.Name, ast.Attribute)):
                continue
            written = use.id if isinstance(use, ast.Name) else use.attr
            name = written if written in syntax else aliases.get(written)
            if name in syntax and (
                not isinstance(use, ast.Name) or written != name or name not in direct or name in other or "*" in other
            ):
                raise SchemaError(
                    f"{file}:{use.lineno}: write `from loxodrome.rules import {name}` above @rule. "
                    f"Remove aliases, star imports and other bindings for {name}."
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
        aliases = {
            item.asname: item.name
            for stmt in tree.body
            if isinstance(stmt, ast.ImportFrom) and stmt.module == "loxodrome.rules" and not stmt.level
            for item in stmt.names
            if item.asname
        }
        if call := _decorator(tree, aliases):
            numbers = _limits(call)
            args = [k for k in call.keywords if k.arg in (*OPTIONS, "exceptions")]
            args += [k for n in numbers for k in n.keywords if (k.arg or "").removeprefix("upper_") in FIELDS]
            if args:
                if beside.exists() or beside.is_symlink():
                    raise SchemaError(f"{file}:{args[0].lineno} and {beside} both supply settings. Keep one.")
                _check_imports(file, tree, call, aliases)
                return _inline(file, source, call, numbers)
    return Settings(beside)


def _inline(file: Path, source: bytes, call: ast.Call, numbers: list[ast.Call]) -> Settings:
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

    def literal(arg: ast.expr, name: str = "") -> Any:
        if isinstance(arg, ast.Constant) and type(arg.value) in (str, int, bool):
            return arg.value
        if isinstance(arg, ast.UnaryOp) and isinstance(arg.op, ast.USub) and isinstance(arg.operand, ast.Constant):
            if type(arg.operand.value) is int:
                return -arg.operand.value
        if isinstance(arg, ast.Constant) and isinstance(arg.value, float):
            raise SchemaError(
                f"{file}:{arg.lineno}: got {arg.value!r}. Give a whole number or a quantity in whole units"
            )
        if isinstance(arg, (ast.Tuple, ast.List)):
            return [literal(item, name) for item in arg.elts]
        if isinstance(arg, ast.Dict):
            items = {}
            for token, value in zip(arg.keys, arg.values):
                if token is None:
                    raise refused(value.lineno)
                key = literal(token)
                if not isinstance(key, str) or key in items:
                    raise SchemaError(f"{file}:{token.lineno}: use distinct literal string keys")
                result.locations.setdefault(key, token.lineno)
                items[key] = literal(value, key)
            return items
        if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id == "mm":
            if name in millimetres and len(arg.args) == 1 and not arg.keywords:
                count = literal(arg.args[0])
                if type(count) is int:
                    return count
        raise refused(arg.lineno)

    def emit(line: int, text: str) -> None:
        result.lines.append(line)
        result.text += text + "\n"

    edits: list[tuple[int, int, int | None]] = []
    for i, number in enumerate(numbers):
        args = {k.arg: k.value for k in number.keywords}
        ends = 2 if isinstance(number.func, ast.Name) and number.func.id == "Band" else 1
        unit = number.args[ends] if len(number.args) > ends else args.get("of")
        if "exact" in args:
            literal(args["exact"])
        for index, prefix in enumerate(("", "upper_")):
            fields = {k: args[prefix + k] for k in FIELDS if prefix + k in args}
            if index and not fields and ends == 1:
                continue
            token = number.args[index] if index < len(number.args) else args.get("upper" if index else "name")
            if not token or not isinstance(name := literal(token), str):
                raise SchemaError(f"{file}:{number.lineno}: give a literal limit name")
            if name.endswith("_mm") and isinstance(unit, ast.Name) and unit.id == "Length":
                millimetres.add(name)
            if index and not fields:
                continue
            result.locations[name] = token.lineno
            values: dict[str, Any] = {}
            for k, arg in fields.items():
                result.locations.setdefault(k, arg.lineno)
                values[k] = literal(arg, name if k != "why" else "")
                if k == "value":
                    if type(values[k]) is not int:
                        raise refused(arg.lineno)
                    token = arg.args[0] if isinstance(arg, ast.Call) else arg
                    if token.lineno == token.end_lineno:
                        edits.append((token.lineno - 1, token.col_offset, token.end_col_offset))
                if not i and not index:
                    emit(arg.lineno, f"{_toml(name) if k == 'value' else k} = {_toml(values[k])}")
            if i or index:
                line = fields.get("value", number).lineno
                emit(line, f"numbers.{_toml(name)} = {_toml(values)}")

    for key in call.keywords:
        if key.arg in OPTIONS:
            option = literal(key.value)
            rendered = _toml(option)
            result.locations[str(key.arg)] = key.lineno
            if key.arg == "severity":
                result.locations[rendered] = key.value.lineno
            emit(key.lineno, f"{key.arg} = {rendered}")
        if key.arg == "exceptions":
            if not isinstance(key.value, ast.List):
                raise refused(key.value.lineno)
            emit(key.lineno, "except = [")
            for item in key.value.elts:
                if not isinstance(item, ast.Call) or not isinstance(item.func, ast.Name) or item.func.id != "When":
                    raise refused(item.lineno)
                if any(k.arg is None for k in item.keywords):
                    raise refused(item.lineno)
                try:
                    change = When(
                        *(literal(a) for a in item.args), **{str(k.arg): literal(k.value) for k in item.keywords}
                    )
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

    # Only plain decimal edits can skip the guest compiler.
    for row, start, end in sorted(edits, reverse=True):
        if code[row][start:end].isdigit():
            code[row] = code[row][:start] + b"?" + code[row][end:]
    result.code = b"".join(code)
    return result
