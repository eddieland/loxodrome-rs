"""Preview edits to settings or example expectations without importing a rule or generating kinds."""

from __future__ import annotations

import ast
import difflib
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import _declared_id

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


def run(folder: Path, write: bool, move_settings: bool = False) -> int:
    """Preview by default. Read every input before writing any output."""
    rules = folder / "rules"
    if not rules.is_dir() or rules.is_symlink():
        raise SchemaError(f"Give a folder containing rules/ ({folder})")
    if move_settings:
        return _move(rules, write)
    changes = {}
    for path in sorted(rules.iterdir()):
        if path.suffix not in (".py", ".rs", ".ts") or not path.is_file():
            continue
        if path.is_symlink():
            raise SchemaError(f"Cannot upgrade a symbolic link: {path}")
        try:
            before = path.read_bytes().decode("utf-8")
            after = _python(before) if path.suffix == ".py" else _foreign(before, path.suffix)
        except (SyntaxError, UnicodeError) as error:
            raise SchemaError(f"{path}: {error}") from None
        if before != after:
            changes[path] = after
            sys.stdout.writelines(
                difflib.unified_diff(before.splitlines(True), after.splitlines(True), f"a/{path}", f"b/{path}")
            )
    if write:
        for path, text in changes.items():
            path.write_bytes(text.encode("utf-8"))
    if changes:
        print(
            "Review each changed example. Use schema only for a target missing from a complete drawing.",
            file=sys.stderr,
        )
        if not write:
            print("Preview only. Add --write to apply.", file=sys.stderr)
    return 0


def _python(source: str) -> str:
    # AST columns count UTF-8 bytes. Edit only the literal. Keep comments, quotes and line endings.
    lines = source.encode().splitlines(True)
    offsets = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != "no_verdict":
            continue
        if len(node.args) == 2 and isinstance(reason := node.args[1], ast.Constant) and reason.value == "missing_thing":
            offsets.add((reason.lineno - 1, reason.col_offset, reason.end_col_offset))
    for i, start, end in sorted(offsets, reverse=True):
        literal = lines[i][start:end]
        if literal in (b'"missing_thing"', b"'missing_thing'"):
            lines[i] = lines[i][:start] + literal.replace(b"missing_thing", b"schema") + lines[i][end:]
    return b"".join(lines).decode()


# Recognise the literal form only. Consume strings and comments before looking for calls.
_QUOTED = r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`"""
_SKIP = rf"//[^\n]*|/\*.*?\*/|{_QUOTED}"


def _foreign(source: str, suffix: str) -> str:
    name = r"\.no_verdict" if suffix == ".rs" else r"(?<![\w.])noVerdict"
    literal = rf"""{name}\s*\(\s*(?:{_QUOTED})\s*,\s*(["'])missing_thing\1\s*,?\s*\)"""
    pattern = re.compile(rf"{_SKIP}|{literal}", re.DOTALL)
    return pattern.sub(lambda m: "schema".join(m[0].rsplit("missing_thing", 1)) if m[1] else m[0], source)


def _move(rules: Path, write: bool) -> int:
    changes: list[tuple[Path, bytes, bytes, bytes]] = []
    for path in sorted(rules.iterdir()):
        if path.suffix != ".py" or not path.is_file():
            continue
        beside = path.with_suffix(".toml")
        if path.is_symlink() or beside.is_symlink():
            raise SchemaError(f"Cannot upgrade a symbolic link: {path} or {beside}")
        author = settings.read(path)
        if author.code is not None or not beside.is_file():
            continue
        siblings = [path.with_suffix(s) for s in (".py", ".ts", ".rs", ".wasm") if s != path.suffix]
        readers = [path, *(other for other in siblings if other.exists())]
        if len(readers) > 1:
            print(f"Keep {beside} because several sources or modules share it.", file=sys.stderr)
            continue
        before = path.read_bytes()
        original = beside.read_bytes()
        try:
            code = before.decode("utf-8")
            toml = original.decode("utf-8").replace("\r\n", "\n")
            ast.parse(before)
        except (SyntaxError, UnicodeError) as error:
            raise SchemaError(f"{path} or {beside}: {error}") from None
        # A helper and its own configuration can have the same stem too.
        if _declared_id(path) is None:
            print(f"Keep {beside} because {path} has no single literal rule id.", file=sys.stderr)
            continue
        try:
            after = _decorate(path, code, toml)
        except (TypeError, KeyError, ValueError, SyntaxError, SchemaError) as error:
            raise SchemaError(f"Keep {beside}. Cannot move settings into {path}: {error}") from None
        changes.append((path, before, after.encode(), original))
        for file, old, new in [(path, code, after), (beside, toml, "")]:
            sys.stdout.writelines(
                difflib.unified_diff(
                    old.splitlines(True), new.splitlines(True), f"a/{file}", f"b/{file}" if new else "/dev/null"
                )
            )
    if changes and not write:
        print("Preview only. Add --write to apply.", file=sys.stderr)
    if write:
        sys.stdout.flush()
        for path, before, updated, original in changes:
            beside = path.with_suffix(".toml")
            with TemporaryDirectory(dir=rules) as work:
                staged = Path(work) / path.name
                staged.write_bytes(updated)
                staged.chmod(path.stat().st_mode)
                if path.read_bytes() != before or beside.read_bytes() != original:
                    raise SchemaError(f"{path} or {beside} changed during upgrade")
                # Publish first. An interrupted move leaves a visible conflict, never lost settings.
                staged.replace(path)
                beside.unlink()
    return 0


def _exception(item: dict[str, Any]) -> str:
    fields = []
    limits = {}
    for name, value in item.items():
        if name in ("where", "any", "severity", "off", "why"):
            fields.append(f"{'any_of' if name == 'any' else name}={value!r}")
        else:
            limits[name] = value
    if limits:
        fields.append(f"limits={limits!r}")
    return "When(" + ", ".join(fields) + ")"


def _ruff(command: list[str], code: str) -> str:
    config = Path(__file__).with_name("rule.toml")
    proc = subprocess.run(
        [sys.executable, "-m", "ruff", *command, "--config", str(config), "-"],
        input=code,
        text=True,
        capture_output=True,
    )
    if proc.returncode:
        raise SchemaError(proc.stderr or "cannot format the decorator")
    return proc.stdout


def _decorate(path: Path, code: str, text: str) -> str:
    data = tomllib.loads(text)
    tree = ast.parse(code)
    call = settings.decorator(tree)
    if not call or not (numbers := settings.limits(call)) or any(k.arg is None for k in call.keywords):
        raise ValueError("declare limits directly in @rule")
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and call in n.decorator_list)
    imports = set()
    lines = code.encode().splitlines(True)
    inserts: list[tuple[int, int, str]] = []
    for i, number in enumerate(numbers):
        if not isinstance(number.func, ast.Name) or number.func.id not in (
            "AtMost",
            "AtLeast",
            "Input",
            "Above",
            "Below",
            "Band",
        ):
            raise ValueError("use a direct limit constructor")
        fields = []
        for index, prefix in enumerate(("", "upper_") if number.func.id == "Band" else ("",)):
            if index >= len(number.args):
                raise ValueError("write the name first")
            name = ast.literal_eval(number.args[index])
            if i or index:
                value = data["numbers"][name]
                spec = value if isinstance(value, dict) else {"value": value}
            else:
                spec = {**data, "value": data[name]}
            for key in ("value", "range", "why"):
                if key not in spec:
                    continue
                value = spec[key]
                if key == "value" and isinstance(value, str):
                    imports.add("Shared")
                    literal = f"Shared({value!r})"
                else:
                    literal = repr(tuple(value) if key == "range" else value)
                fields.append(f"{prefix}{key}={literal}")
        last = (number.keywords or number.args)[-1]
        assert last.end_lineno and last.end_col_offset
        inserts.append((last.end_lineno, last.end_col_offset, ", " + ", ".join(fields)))
    for arg in call.keywords:
        if arg.arg == "limit":
            options = [f"{k}={data[k]!r}" for k in ("severity", "trial", "when") if k in data]
            inserts.append((arg.lineno, arg.col_offset, ", ".join(options) + ", "))
    if "except" in data:
        if data["except"]:
            imports.add("When")
        last_arg = call.keywords[-1]
        assert last_arg.end_lineno and last_arg.end_col_offset
        inserts.append(
            (
                last_arg.end_lineno,
                last_arg.end_col_offset,
                ", exceptions=[" + ", ".join(_exception(ex) for ex in data["except"]) + "]",
            )
        )
    for line, col, part in sorted(inserts, reverse=True):
        raw = lines[line - 1]
        lines[line - 1] = raw[:col] + part.encode() + raw[col:]
    # Lift whole and trailing comments in order. Never mistake a quoted hash for a comment.
    if '"""' in text or "'" * 3 in text:
        raise ValueError("move multiline strings by hand")
    comments = [m[1] for m in re.finditer(r""""(?:[^"\\]|\\.)*"|'[^']*'|(#.*)""", text) if m[1]]
    lines[call.lineno - 1 : call.lineno - 1] = [(c + "\n").encode() for c in comments]
    if imports:
        at = next(
            (n.lineno for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "loxodrome.rules"), None
        )
        if not at:
            raise ValueError("import from loxodrome.rules directly")
        lines.insert(at - 1, ("from loxodrome.rules import " + ", ".join(sorted(imports)) + "\n").encode())
    result = b"".join(lines).decode()
    if imports:
        result = _ruff(["check", "--select", "I", "--fix"], result)
    result = _ruff(["format"], result)
    # Never drop an unrecognised field or silently change a value during migration.
    tree = ast.parse(result)
    call = settings.decorator(tree)
    assert call
    new = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and call in n.decorator_list)
    if new.lineno != function.lineno:
        # Ordinary Wasm encodes source lines for literals and faults even without DWARF.
        output = result.splitlines(True)
        output.insert(call.lineno - 1, f"# lox: original def at {function.lineno}\n")
        result = "".join(output)
    lowered = settings._Reader(path, tree, call).lower(result.encode(), call, settings.limits(call))
    if tomllib.loads(lowered.text) != data:
        raise ValueError("the decorator cannot represent every setting")
    return result.replace("\n", "\r\n") if "\r\n" in code else result
