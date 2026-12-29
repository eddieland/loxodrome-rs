"""Preview edits to settings or example expectations without importing a rule or generating kinds."""

from __future__ import annotations

import ast
import difflib
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import _declared_id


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
        if path.suffix not in (".py", ".rs", ".ts") or not path.is_file():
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
            if path == min(readers):
                print(f"Keep {beside} because several sources or modules share it.", file=sys.stderr)
            continue
        before = path.read_bytes()
        original = beside.read_bytes()
        try:
            code = before.decode("utf-8")
            toml = original.decode("utf-8")
            if path.suffix == ".py":
                ast.parse(before)
        except (SyntaxError, UnicodeError) as error:
            raise SchemaError(f"{path} or {beside}: {error}") from None
        # A helper and its own configuration can have the same stem too.
        if path.suffix == ".py" and _declared_id(path) is None:
            print(f"Keep {beside} because {path} has no single literal rule id.", file=sys.stderr)
            continue
        newline = "\r\n" if "\r\n" in code else "\n"
        start, prefix, end = (
            ("# /// lox", "#", "# ///") if path.suffix == ".py" else ("// region lox", "//", "// endregion")
        )
        lines = toml.replace("\r\n", "\n").removesuffix("\n").split("\n")
        block = [start, *(prefix + " " + line if line else prefix for line in lines), end, ""]
        after = code + ("" if code.endswith("\n") else newline) + newline + newline.join(block)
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
