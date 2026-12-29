"""Resolve declaration-only settings, which have no program counter in Wasm."""

from __future__ import annotations

import ast
import re
from typing import Any

Record = dict[str, Any]


def declaration(side: Record, name: str, *, exact: bool = False) -> Record | None:
    """Require one direct declaration of this compiled limit in the captured file."""
    if exact and name in side.get("comparison", {}):
        file = side["rule_file"]
        text = side["sources"][file]
        if '"""' in text or "'" * 3 in text:
            return None
        # Only the simple table is unambiguous. Confirm the value against
        # the declaration in the compiled module, not a comment or example.
        inside = False
        found = []
        expected = re.escape(side["comparison"][name])
        for i, raw in enumerate(text.split("\n"), 1):
            item = raw.split("#", 1)[0].strip()
            if item.startswith("["):
                inside = item == "[comparison]"
            elif inside and re.fullmatch(rf"""{re.escape(name)}\s*=\s*["']{expected}["']""", item):
                found.append(i)
        return {"file": file, "line": found[0]} if len(found) == 1 else None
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
    tree = ast.parse(text)
    for node in tree.body:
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
                if call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value == name:
                    option = next((k.value for k in call.keywords if k.arg == "exact"), None)
                    if not exact or not option:
                        candidates.append(call.lineno)
                    elif isinstance(option, ast.Constant) and isinstance(option.value, bool):
                        candidates.append(option.lineno)
                    elif isinstance(option, ast.Name):
                        assignments = [
                            stmt
                            for stmt in tree.body
                            if isinstance(stmt, ast.Assign)
                            and len(stmt.targets) == 1
                            and isinstance(stmt.targets[0], ast.Name)
                            and stmt.targets[0].id == option.id
                            and isinstance(stmt.value, ast.Constant)
                            and isinstance(stmt.value.value, bool)
                            and stmt.lineno < dec.lineno
                        ]
                        writes = [
                            n
                            for n in ast.walk(tree)
                            if isinstance(n, ast.Name) and n.id == option.id and isinstance(n.ctx, ast.Store)
                        ]
                        if len(assignments) != 1 or len(writes) != 1:
                            return None
                        candidates.append(assignments[0].value.lineno)
                    else:
                        return None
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
            if exact and options:
                j = options[0]
                if len(options) != 1:
                    return None
                if rust and tokens[j - 1 : j + 3] != [".", "exact", "(", ")"]:
                    return None
                if not rust and (tokens[j + 1] != ":" or tokens[j + 2] not in ("true", "false")):
                    return None
                candidates.append(j)
            else:
                candidates.append(i)
    return text.count("\n", 0, positions[candidates[0]]) + 1 if len(candidates) == 1 else None


def moved_read(before: Record, after: Record, choice: Record) -> bool:
    """Require a single moved read across the guard, with the rest of the rule intact."""
    guard, missing = ("before", "after") if before["status"] == "no_comparison" else ("after", "before")
    a, b = choice[guard].get("code"), choice[missing].get("code")
    if not a or not b or a["file"] != b["file"]:
        return False
    file = a["file"]
    sources = [dict(side["sources"]) for side in (before, after)]
    old, new = [s.pop(file).split("\n") for s in sources]
    if guard == "after":
        old, new = new, old
    moved = new.pop(b["line"] - 1)
    if sources[0] != sources[1] or old.count(moved) != 1 or b["line"] > a["line"]:
        return False
    i = old.index(moved)
    return bool(i >= a["line"] and old[:i] + old[i + 1 :] == new)
