"""Read the ids claimed beside Python rules without running Node or Cargo."""

from __future__ import annotations

import re
from pathlib import Path

from loxodrome.rules.errors import SchemaError

# Consume comments and strings whole. Neither a commented-out declaration nor
# an id in an example drawing is the rule's id.
_TOKEN = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\w+|\.\.\.|\S""", re.S)


def rule_id(file: Path) -> str:
    """Require a literal in the rule declaration. A computed id needs a real foreign build."""
    source = file.read_text(encoding="utf-8")
    tokens = [t for t in _TOKEN.findall(source) if not t.startswith(("//", "/*"))]
    value = _typescript(tokens) if file.suffix == ".ts" else _rust(tokens)
    if value and value[0] in "\"'`" and "\\" not in value and "${" not in value:
        return value[1:-1]
    raise SchemaError(f"{file}: cannot check for duplicate rule ids. Write a literal id or run make judge")


def _rust(tokens: list[str]) -> str | None:
    # pub const RULE: Rule<...> = Rule::new("id", ...)
    for i, token in enumerate(tokens):
        if token == "const" and tokens[i + 1 : i + 3] == ["RULE", ":"]:
            for j in range(i + 3, len(tokens) - 7):
                if tokens[j] == "=":
                    if tokens[j + 1 : j + 6] == ["Rule", ":", ":", "new", "("] and tokens[j + 7] == ",":
                        return tokens[j + 6]
                    return None
    return None


def _typescript(tokens: list[str]) -> str | None:
    # Only direct properties of the object exported as the rule count.
    for i, token in enumerate(tokens):
        if token == "export" and tokens[i + 1 : i + 5] == ["default", "rule", "(", "{"]:
            break
    else:
        return None
    depth = 0
    value = None
    for j in range(i + 5, len(tokens)):
        token = tokens[j]
        if depth == 0 and token == "}":
            return value
        if depth == 0 and tokens[j - 1] in ("{", ","):
            if token in ("...", "["):
                return None
            if token in ("id", '"id"', "'id'"):
                if value or j + 3 >= len(tokens) or tokens[j + 1] != ":" or tokens[j + 3] not in (",", "}"):
                    return None
                value = tokens[j + 2]
        if token in ("(", "[", "{"):
            depth += 1
        elif token in (")", "]", "}"):
            depth -= 1
    return None
