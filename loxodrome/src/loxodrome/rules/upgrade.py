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
    changes: dict[Path, tuple[str, str | None]] = {}
    for path in sorted(rules.iterdir()):
        if path.suffix not in ((".py",) if move_settings else (".py", ".rs", ".ts")) or not path.is_file():
            continue
        beside = path.with_suffix(".toml")
        if path.is_symlink() or (move_settings and beside.is_symlink()):
            raise SchemaError(f"Cannot upgrade a symbolic link: {path}")
        try:
            before = path.read_bytes().decode("utf-8")
            if move_settings:
                settings.read(path)
                if not beside.is_file() or _declared_id(path) is None:
                    continue
                if any(path.with_suffix(s).exists() for s in (".ts", ".rs", ".wasm")):
                    print(f"Keep {beside} because several sources or modules share it.", file=sys.stderr)
                    continue
                original = beside.read_bytes().decode("utf-8")
                after = _decorate(path, before, original)
                changes[beside] = (original, None)
            else:
                after = _python(before) if path.suffix == ".py" else _foreign(before, path.suffix)
        except (TypeError, KeyError, ValueError, SyntaxError, UnicodeError) as error:
            raise SchemaError(f"{path}: {error}") from None
        if before != after:
            changes[path] = (before, after)
    for path, (old, new) in changes.items():
        sys.stdout.writelines(
            difflib.unified_diff(
                old.splitlines(True),
                (new or "").splitlines(True),
                f"a/{path}",
                f"b/{path}" if new is not None else "/dev/null",
            )
        )
    if write and changes:
        sys.stdout.flush()
        with TemporaryDirectory(dir=rules) as work:
            for path, (old, new) in changes.items():
                if path.is_symlink() or path.read_bytes() != old.encode():
                    raise SchemaError(f"{path} changed during upgrade")
                if new is not None:
                    staged = Path(work) / path.name
                    staged.write_bytes(new.encode())
                    staged.chmod(path.stat().st_mode)
            # Publish sources first. An interrupted move leaves a visible conflict.
            for path, (_, new) in changes.items():
                if new is not None:
                    (Path(work) / path.name).replace(path)
            for path, (_, new) in changes.items():
                if new is None:
                    path.unlink()
    if changes and not move_settings:
        print(
            "Review each changed example. Use schema only for a target missing from a complete drawing.",
            file=sys.stderr,
        )
    if changes and not write:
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


def _exception(item: dict[str, Any]) -> str:
    changes = {k: v for k, v in item.items() if k not in settings.EXCEPTION}
    fields = [f"{'any_of' if k == 'any' else k}={v!r}" for k, v in item.items() if k not in changes]
    if changes:
        fields.append(f"limits={changes!r}")
    return "When(" + ", ".join(fields) + ")"


def _decorate(path: Path, code: str, text: str) -> str:
    data = tomllib.loads(text)
    tree = ast.parse(code)
    call = settings.decorator(tree)
    if not call or not (numbers := settings.limits(call)):
        raise ValueError("declare limits directly in @rule")
    lines = code.encode().splitlines(True)
    imports = set()

    # Insert from right to left so earlier AST byte offsets and Python comments survive.
    def append(to: ast.Call, fields: list[str]) -> None:
        last = (to.keywords or to.args)[-1]
        assert last.end_lineno and last.end_col_offset
        row, col = last.end_lineno - 1, last.end_col_offset
        lines[row] = lines[row][:col] + (", " + ", ".join(fields)).encode() + lines[row][col:]

    options = [f"{k}={data[k]!r}" for k in settings.OPTIONS if k in data]
    if "except" in data:
        if data["except"]:
            imports.add("When")
        options.append("exceptions=[" + ", ".join(map(_exception, data["except"])) + "]")
    if options:
        append(call, options)
    names = ("AtMost", "AtLeast", "Below", "Above", "Band", "Input")
    for number in sorted(numbers, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        if not isinstance(number.func, ast.Name) or number.func.id not in names:
            raise ValueError("use a direct limit constructor")
        fields = []
        for i, prefix in enumerate(("", "upper_") if number.func.id == "Band" else ("",)):
            if i >= len(number.args):
                raise ValueError("write the name first")
            name = ast.literal_eval(number.args[i])
            spec = data["numbers"][name] if i or number is not numbers[0] else {**data, "value": data[name]}
            if not isinstance(spec, dict):
                spec = {"value": spec}
            for key in settings.FIELDS:
                if key in spec:
                    value = spec[key]
                    literal = repr(tuple(value) if key == "range" else value)
                    if key == "value" and isinstance(value, str):
                        imports.add("Shared")
                        literal = f"Shared({literal})"
                    fields.append(f"{prefix}{key}={literal}")
        append(number, fields)
    if '"""' in text or "'" * 3 in text:
        raise ValueError("move multiline strings by hand")
    comments = [m[1] for line in text.splitlines() for m in settings.COMMENT.finditer(line) if m[1]]
    lines[call.lineno - 1 : call.lineno - 1] = [(c + "\n").encode() for c in comments]
    if imports:
        at = next(
            (n.lineno for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "loxodrome.rules"), None
        )
        if not at:
            raise ValueError("import from loxodrome.rules directly")
        lines.insert(at - 1, ("from loxodrome.rules import " + ", ".join(sorted(imports)) + "\n").encode())
    result = b"".join(lines).decode()
    for command in ([["check", "--select", "I", "--fix"]] if imports else []) + [["format"]]:
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", *command, "--config", str(Path(__file__).with_name("rule.toml")), "-"],
            input=result,
            text=True,
            capture_output=True,
        )
        if proc.returncode:
            raise ValueError(proc.stderr or "cannot format the decorator")
        result = proc.stdout
    # An unrecognised field must never disappear on migration.
    tree = ast.parse(result)
    call = settings.decorator(tree)
    if not call or tomllib.loads(settings.inline(path, result.encode(), tree, call).text) != data:
        raise ValueError("the decorator cannot represent every setting")
    return result.replace("\n", "\r\n") if "\r\n" in code else result
