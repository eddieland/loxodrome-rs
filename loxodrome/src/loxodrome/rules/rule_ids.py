"""Read a single literal rule id from Rust or TypeScript without executing either file."""

from __future__ import annotations

import tree_sitter_rust
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser, Query, QueryCursor

_RUST = Language(tree_sitter_rust.language())
_TYPESCRIPT = Language(tree_sitter_typescript.language_typescript())

# Count constructors separately from declarations. A second constructor is
# ambiguous even when only one of them supplies a literal.
_RUST_RULE = Query(
    _RUST,
    """
    (const_item name: (identifier) @name value: (_) @value (#eq? @name "RULE"))
    (call_expression function: (scoped_identifier path: (identifier) @class name: (identifier) @method)
        (#eq? @class "Rule") (#eq? @method "new")) @call
    """,
)
_TYPESCRIPT_RULE = Query(
    _TYPESCRIPT,
    """
    (export_statement value: (_) @value)
    (call_expression function: (identifier) @name (#eq? @name "rule")) @call
    """,
)


def literal(source: bytes, *, rust: bool) -> str:
    """Return an empty string when the file cannot establish one literal id."""
    language, query = (_RUST, _RUST_RULE) if rust else (_TYPESCRIPT, _TYPESCRIPT_RULE)
    root = Parser(language).parse(source).root_node
    if root.has_error:
        return ""
    found = QueryCursor(query).captures(root)
    calls, values = found.get("call", []), found.get("value", [])
    if len(calls) != 1 or len(values) != 1:
        return ""
    call, value = calls[0], values[0]
    if value.parent is None or value.parent.parent != root:
        return ""
    # Rust builders such as Rule::new(...).reach(...) keep the original id.
    while rust and value != call and value.type == "call_expression":
        method = value.child_by_field_name("function")
        if method is None or method.type != "field_expression":
            return ""
        receiver = method.child_by_field_name("value")
        if receiver is None:
            return ""
        value = receiver
    args = call.child_by_field_name("arguments")
    if value != call or args is None:
        return ""
    items = [item for item in args.named_children if not item.is_extra]
    if not items:
        return ""
    name = items[0] if rust else _property(items[0])
    if name is None or name.type not in ("string_literal", "string"):
        return ""
    text = (name.text or b"")[1:-1].decode("utf-8")
    return text if all(c.isalnum() or c in "._-" for c in text) else ""


def _property(obj: Node) -> Node | None:
    """An object spread, computed key or second id could replace the first id."""
    if obj.type != "object":
        return None
    result = None
    for member in obj.named_children:
        if member.is_extra:
            continue
        key = member.child_by_field_name("key") or member.child_by_field_name("name")
        if member.type == "shorthand_property_identifier":
            key = member
        elif key is None or key.type != "property_identifier":
            return None
        if b"\\" in (key.text or b""):
            return None
        if key.text == b"id":
            if result is not None or member.type != "pair":
                return None
            result = member.child_by_field_name("value")
    return result
