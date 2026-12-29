"""Locate the author's TOML. The engine interprets it."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError


@dataclass(frozen=True)
class Settings:
    """TOML with original line numbers and, for an inline block, the code before it."""

    path: Path
    text: str
    code: bytes | None = None

    def fill(self, layout: str, said: str) -> str:
        """Return the ordinary filled declaration or locate a rejected setting."""
        try:
            return core.fill_settings(layout, said, self.text)
        except ValueError as wrong:
            message = str(wrong)
            if self.code is not None:
                if match := re.match(r"(?:this is no TOML, )?line (\d+): ", message):
                    raise SchemaError(f"{self.path}:{match[1]}: {message[match.end() :]}") from None
                if self.path.suffix == ".py" and (line := _declaration_line(self.code, message)):
                    raise SchemaError(f"{self.path}:{line}: {message}") from None
            raise SchemaError(f"{self.path}: {message}") from None


def read(file: Path, source: bytes | None = None) -> Settings:
    """Read one settings source, including an empty file if present."""
    beside = file.with_suffix(".toml")
    if file.suffix in (".py", ".ts", ".rs") and file.is_file():
        if source is None:
            source = file.read_bytes()
        try:
            block = core.inside(str(file), source.decode("utf-8"))
        except ValueError as wrong:
            raise SchemaError(str(wrong)) from None
        if block is not None:
            offset, text = block
            return Settings(file, text, source[:offset])
    try:
        return Settings(beside, beside.read_text(encoding="utf-8") if beside.is_file() else "")
    except UnicodeError as error:
        raise SchemaError(f"{beside}: {error}") from None


def _declaration_line(code: bytes, message: str) -> int | None:
    # Unit suffixes and reserved names are diagnosed before the engine reads TOML.
    for node in ast.parse(code).body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            for arg in ast.walk(decorator):
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    if f'"{arg.value}"' in message or f"`{arg.value}`" in message:
                        return arg.lineno
    return None
