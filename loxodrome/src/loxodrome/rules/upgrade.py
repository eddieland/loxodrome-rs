"""Show edits to example expectations without importing a rule or generating kinds."""

from __future__ import annotations

import ast
import difflib
import re
import sys
from io import StringIO
from pathlib import Path

from loxodrome.rules.errors import SchemaError


def run(folder: Path, write: bool, result: dict[str, object] | None = None) -> int:
    """Preview by default. Read every input before writing any output."""
    rules = folder / "rules"
    if not rules.is_dir() or rules.is_symlink():
        raise SchemaError(f"Give a folder containing rules/ ({folder})")
    diff = StringIO()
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
            (sys.stdout if result is None else diff).writelines(
                difflib.unified_diff(before.splitlines(True), after.splitlines(True), f"a/{path}", f"b/{path}")
            )
    if result is not None:
        result.update(diff=diff.getvalue(), write=write)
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
