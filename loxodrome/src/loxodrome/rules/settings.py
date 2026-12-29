"""Lower literal decorator arguments to the engine's existing settings input."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError

Severity = Literal["info", "warning", "error"]
Timing = Literal["instant", "debounced", "on demand", "batch"]
Place = dict[str, str | bool]


@dataclass(frozen=True)
class Shared:
    """Take value, range and reason from this name in the schema."""

    name: str


@dataclass(frozen=True)
class When:
    """Match all properties in a place, or one of several places. Keep exceptions in order."""

    where: Place | None = None
    any_of: list[Place] | None = field(default=None, kw_only=True)
    limits: dict[str, int] | None = field(default=None, kw_only=True)
    off: bool | None = field(default=None, kw_only=True)
    severity: Severity | None = field(default=None, kw_only=True)
    why: str | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class Settings:
    """TOML plus a source map. Only a direct integer argument can change without rebuilding."""

    path: Path
    text: str
    code: bytes | None = None
    locations: dict[str, int] = field(default_factory=dict)
    lines: tuple[int, ...] = ()

    def fill(self, layout: str, said: str) -> str:
        """Leave names, units, severity, selectors, ranges and shared references to the engine."""
        try:
            return core.fill_settings(layout, said, self.text)
        except ValueError as wrong:
            message = str(wrong)
            if self.code is None:
                raise SchemaError(f"{self.path}: {message}") from None
            line = self.locations["@rule"]
            match = re.match(r"(?:this is no TOML, )?line (\d+): ", message)
            if match and 0 < int(match[1]) <= len(self.lines):
                line = self.lines[int(match[1]) - 1]
                message = message[match.end() :]
            else:
                # An exception can have its own severity. Resolve the rejected spelling first.
                words = re.findall(r'"[^"]+"', message)[-1:] if message.startswith("`severity`") else []
                for word in [*reversed(words), *re.findall(r"[\w.-]+", message)]:
                    if word in self.locations:
                        line = self.locations[word]
                        break
            raise SchemaError(f"{self.path}:{line}: {message}") from None


def _toml(value: object) -> str:
    if isinstance(value, (tuple, list)):
        return "[" + ", ".join(map(_toml, value)) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{_toml(key)} = {_toml(item)}" for key, item in value.items()) + " }"
    if type(value) in (int, str, bool):
        return json.dumps(value, ensure_ascii=False).replace("\x7f", r"\u007f")
    raise ValueError("use a string, boolean or integer literal")


def decorator(tree: ast.Module) -> ast.Call | None:
    """Find a direct rule declaration without importing the module."""
    return next(
        (
            d
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            for d in node.decorator_list
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "rule"
        ),
        None,
    )


def limits(call: ast.Call) -> list[ast.Call]:
    """The main comparison followed by the additional measurements, in declaration order."""
    args = {arg.arg: arg.value for arg in call.keywords}
    primary = args.get("limit")
    extra = args.get("numbers", ast.List(elts=[]))
    if isinstance(primary, ast.Call) and isinstance(extra, (ast.List, ast.Tuple)):
        result = [primary, *(item for item in extra.elts if isinstance(item, ast.Call))]
        if len(result) == len(extra.elts) + 1:
            return result
    return []


_RULE = {"severity", "when", "trial", "exceptions"}
_FIELDS = {"value", "range", "why"}


class _Reader:
    def __init__(self, file: Path, tree: ast.Module, call: ast.Call) -> None:
        self.file = file
        self.locations = {"@rule": call.lineno}
        self.constants: dict[str, ast.expr] = {}
        self.mask: list[ast.expr] = []
        # Never mask a module assignment. The body or an example might also read it.
        assigned = [n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
        for node in tree.body:
            if node.lineno >= call.lineno:
                break
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for name in targets:
                    if isinstance(name, ast.Name) and name.id.isupper() and assigned.count(name.id) == 1:
                        self.constants[name.id] = node.value

    def literal(self, node: ast.expr) -> Any:
        if isinstance(node, ast.Name) and node.id in self.constants:
            node = self.constants[node.id]
        try:
            for part in ast.walk(node):
                if isinstance(part, (ast.Call, ast.BinOp)):
                    raise ValueError
                if isinstance(part, ast.Dict):
                    keys = [ast.literal_eval(k) if k else None for k in part.keys]
                    if any(type(k) is not str for k in keys) or len(set(keys)) != len(keys):
                        raise SchemaError(f"{self.file}:{part.lineno}: use distinct literal string keys")
                    for key, token in zip(keys, part.keys):
                        assert token is not None
                        self.locations.setdefault(str(key), token.lineno)
            value = ast.literal_eval(node)
            _toml(value)
            return value
        except (ValueError, TypeError):
            raise SchemaError(
                f"{self.file}:{node.lineno}: use a literal or a local uppercase literal constant"
            ) from None

    def exception(self, item: ast.expr) -> dict[str, object]:
        if not isinstance(item, ast.Call) or not isinstance(item.func, ast.Name) or item.func.id != "When":
            raise SchemaError(f"{self.file}:{item.lineno}: write When(...) in exceptions")
        try:
            change = When(
                *(self.literal(n) for n in item.args), **{str(k.arg): self.literal(k.value) for k in item.keywords}
            )
            if change.severity is not None:
                location = next(k.value.lineno for k in item.keywords if k.arg == "severity")
                self.locations.setdefault(_toml(change.severity), location)
            fields = {
                "where": change.where,
                "any": change.any_of,
                "off": change.off,
                "severity": change.severity,
                "why": change.why,
            }
            overrides = change.limits if change.limits is not None else {}
            if not isinstance(overrides, dict) or fields.keys() & overrides.keys():
                raise ValueError("use limits={name: value} only for limit overrides")
            return {**{k: v for k, v in fields.items() if v is not None}, **overrides}
        except (TypeError, ValueError) as error:
            raise SchemaError(f"{self.file}:{item.lineno}: {error}") from None

    def number(self, node: ast.expr) -> object:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Shared":
            if len(node.args) == 1 and not node.keywords and isinstance(key := self.literal(node.args[0]), str):
                self.locations[key] = node.lineno
                return key
        elif type(value := self.literal(node)) is int:
            if isinstance(node, ast.Constant) or (isinstance(node, ast.UnaryOp) and node.lineno == node.end_lineno):
                self.mask.append(node)
            return value
        raise SchemaError(f"{self.file}:{node.lineno}: give an integer or Shared(name)")

    def lower(self, source: bytes, call: ast.Call, numbers: list[ast.Call]) -> Settings:
        rows: list[tuple[int, str]] = []
        extras: list[tuple[int, str]] = []
        for arg in call.keywords:
            if arg.arg in _RULE:
                key = str(arg.arg)
                self.locations[key] = arg.lineno
                if key == "exceptions":
                    if not isinstance(arg.value, ast.List):
                        raise SchemaError(f"{self.file}:{arg.lineno}: give a list of When(...)")
                    rows.append((arg.lineno, "except = ["))
                    rows.extend((n.lineno, _toml(self.exception(n)) + ",") for n in arg.value.elts)
                    rows.append((arg.lineno, "]"))
                else:
                    rendered = _toml(self.literal(arg.value))
                    if key == "severity":
                        self.locations[rendered] = arg.value.lineno
                    rows.append((arg.lineno, f"{key} = {rendered}"))
        if not numbers:
            raise SchemaError(f"{self.file}:{call.lineno}: declare limits directly in @rule")
        for i, number in enumerate(numbers):
            args = {k.arg: k.value for k in number.keywords}
            for index, prefix in enumerate(("", "upper_")):
                node = number.args[index] if len(number.args) > index else args.get("upper" if index else "name")
                if index and not any(prefix + k in args for k in _FIELDS):
                    continue
                if node is None or not isinstance(name := self.literal(node), str):
                    raise SchemaError(f"{self.file}:{number.lineno}: use a literal limit name")
                self.locations[name] = node.lineno
                fields: dict[str, object] = {}
                for key in ("value", "range", "why"):
                    if prop := args.get(prefix + key):
                        self.locations.setdefault(key, prop.lineno)
                        fields[key] = self.number(prop) if key == "value" else self.literal(prop)
                        if not i and not index:
                            rows.append(
                                (prop.lineno, f"{_toml(name) if key == 'value' else key} = {_toml(fields[key])}")
                            )
                if i or index:
                    shared = isinstance(fields.get("value"), str) and len(fields) == 1
                    extras.append((node.lineno, f"{_toml(name)} = {_toml(fields['value'] if shared else fields)}"))
        if extras:
            rows.extend([(call.lineno, "[numbers]"), *extras])
        # AST columns are UTF-8 byte offsets. Retain every other byte, including newlines.
        code = source.splitlines(True)
        for span in sorted(self.mask, key=lambda n: (n.lineno, n.col_offset), reverse=True):
            raw = code[span.lineno - 1]
            code[span.lineno - 1] = raw[: span.col_offset] + b"?" + raw[span.end_col_offset :]
        return Settings(
            self.file, "".join(s + "\n" for _, s in rows), b"".join(code), self.locations, tuple(n for n, _ in rows)
        )


def read(file: Path, source: bytes | None = None) -> Settings:
    """Choose exactly one source. Also used by watch on a warm edit, without importing code."""
    beside = file.with_suffix(".toml")
    if file.suffix == ".py" and file.is_file():
        source = file.read_bytes() if source is None else source
        try:
            tree = ast.parse(source, filename=str(file))
        except SyntaxError as error:
            raise SchemaError(f"{file}:{error.lineno}: {error.msg}") from None
        if call := decorator(tree):
            numbers = limits(call)
            inline = [k for k in call.keywords if k.arg in _RULE]
            inline += [k for n in numbers for k in n.keywords if (k.arg or "").removeprefix("upper_") in _FIELDS]
            if inline:
                if beside.exists() or beside.is_symlink():
                    raise SchemaError(f"{file}:{inline[0].lineno} and {beside} both supply settings. Keep one.")
                return _Reader(file, tree, call).lower(source, call, numbers)
    return Settings(beside, beside.read_text(encoding="utf-8") if beside.is_file() else "")
