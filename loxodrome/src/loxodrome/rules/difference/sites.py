"""Resolve declaration-only settings, which have no program counter in Wasm."""

from __future__ import annotations

import ast
import re
from typing import Any

Record = dict[str, Any]


def declaration(side: Record, name: str, *, exact: bool = False) -> Record | None:
    """Require one direct declaration of this compiled limit in the captured file."""
    file = side["main"]
    text = side["sources"][file]
    line = _python(text, name, exact) if file.endswith(".py") else _foreign(text, name, exact, file.endswith(".rs"))
    return {"file": file, "line": line} if line else None


def verified(side: Record, site: Record | None) -> Record | None:
    """Keep only lines that exist in the recorded listings."""
    if site and (text := side["sources"].get(site.get("file"))):
        line = site.get("line")
        lines = text.split("\n")
        if isinstance(line, int) and 0 < line <= len(lines) and lines[line - 1].strip():
            return site
    return None


def _python(text: str, name: str, exact: bool) -> int | None:
    candidates = []
    for node in ast.parse(text).body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Name) or dec.func.id != "rule":
                continue
            for field in dec.keywords:
                if not name and field.arg == "each":
                    candidates.append(field.lineno)
                call = field.value
                if field.arg != "limit" or not isinstance(call, ast.Call):
                    continue
                if any(isinstance(a, ast.Constant) and a.value == name for a in call.args):
                    option = next((k.lineno for k in call.keywords if k.arg == "exact"), None)
                    candidates.append(option if exact and option else call.lineno)
    return candidates[0] if len(candidates) == 1 else None


# Accept the literal forms emitted in the guides. Refuse indirect declarations,
# raw strings and nested comments instead of locating a similar bit of text.
_TOKENS = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|[^\s]""", re.S)


def _foreign(text: str, name: str, exact: bool, rust: bool) -> int | None:
    if "`" in text or 'r#"' in text:
        return None
    tokens, positions = [], []
    for match in _TOKENS.finditer(text):
        token = match[0]
        if token.startswith(("/*", "//")):
            if "/*" in token[2:]:
                return None
            continue
        tokens.append(token)
        positions.append(match.start())
    prefix = ["const", "RULE", ":"] if rust else ["export", "default", "rule", "(", "{"]
    starts = [i for i in range(len(tokens)) if tokens[i : i + len(prefix)] == prefix]
    if len(starts) != 1:
        return None
    start = starts[0] + len(prefix)
    stop = ";" if rust else "judge"
    if stop not in tokens[start:]:
        return None
    end = tokens.index(stop, start)
    candidates = []
    for i in range(start, end):
        if not name:
            if tokens[i - 1 : i + 2] == [".", "each", "("] or (not rust and tokens[i : i + 2] == ["each", ":"]):
                candidates.append(i)
        elif tokens[i].lower() in ("atmost", "atleast", "above", "below", "band"):
            if tokens[i + 1 : i + 3] not in (["(", f'"{name}"'], ["(", f"'{name}'"]):
                continue
            if not rust and tokens[i - 2 : i] != ["limit", ":"]:
                continue
            if ")" not in tokens[i:end]:
                return None
            close = tokens.index(")", i, end)
            options = [j for j in range(i, min(end, close + 3)) if tokens[j] == "exact"]
            candidates.append(options[0] if exact and len(options) == 1 else i)
    return text.count("\n", 0, positions[candidates[0]]) + 1 if len(candidates) == 1 else None
