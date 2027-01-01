"""Single decisions in the rule and its local helpers, never the drawing builders."""

import ast
from collections.abc import Iterator
from dataclasses import dataclass

# Prior, most plausible first. No input from the example score.
ORDER = "boundary end link neighbour case unknown logic unit extreme skip".split()
LIMIT = {"AtMost": "Below", "AtLeast": "Above", "Below": "AtMost", "Above": "AtLeast"}
WORDS = {"AtMost": "at most", "Below": "less than", "AtLeast": "at least", "Above": "more than"}
OPS = {ast.Lt: "Below", ast.LtE: "AtMost", ast.Gt: "Above", ast.GtE: "AtLeast"}
SIGNS = dict(zip(OPS.values(), ["<", "<=", ">", ">="], strict=True))


@dataclass(frozen=True)
class Slip:
    """A reproducible edit with a location in the original."""

    kind: str
    line: int
    change: str
    source: str


def decisions(tree: ast.Module) -> Iterator[ast.AST]:
    """Follow direct local calls from the decorated function."""
    functions = {f.name: f for f in tree.body if isinstance(f, ast.FunctionDef)}
    todo = [
        f
        for f in functions.values()
        if any(isinstance(d, ast.Call) and ast.unparse(d.func) == "rule" for d in f.decorator_list)
    ]
    if len(todo) != 1:
        raise ValueError("expected one @rule")
    seen = set()
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        for n in ast.walk(f):
            yield n
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in functions:
                todo.append(functions[n.func.id])


def slips(source: str) -> list[Slip]:
    """Splice at AST byte offsets. Preserve comments and example code outside the edit."""
    tree = ast.parse(source)
    nodes = list(decisions(tree))
    offsets = [0]
    for line in source.encode().splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    imports = next(i for i in tree.body if isinstance(i, ast.ImportFrom) and i.module == "loxodrome.rules")
    names = {a.name for a in imports.names}
    result = {}

    def span(node: ast.expr | ast.stmt) -> tuple[int, int]:
        start = offsets[node.lineno - 1] + node.col_offset
        end = offsets[node.end_lineno - 1] + node.end_col_offset
        return start, end

    def add(
        kind: str,
        node: ast.expr | ast.stmt,
        replacement: str,
        change: str,
        need: str = "",
        also: list[tuple[ast.expr, str]] | None = None,
    ) -> None:
        edited = source.encode()
        for start, end, value in sorted(
            [(*span(n), text) for n, text in [(node, replacement), *(also or [])]], reverse=True
        ):
            edited = edited[:start] + value.encode() + edited[end:]
        need = ", ".join(x for x in need.split(", ") if x not in names)
        if need:
            pos = offsets[imports.lineno - 1]
            edited = edited[:pos] + f"from loxodrome.rules import {need}\n".encode() + edited[pos:]
        result[edited] = Slip(kind, node.lineno, change, edited.decode())

    # A typed limit spells one decision twice. Keep its annotation and tests in sync.
    lone_guards = {n.body[0]: n for n in nodes if isinstance(n, ast.For) and len(n.body) == 1}
    typed = set()
    for arg in nodes:
        if not isinstance(arg, ast.arg) or not isinstance(arg.annotation, ast.Subscript):
            continue
        annotation = arg.annotation.value
        old = ast.unparse(annotation)
        if old not in LIMIT:
            continue
        new = LIMIT[old]
        tests = []
        need = new
        for test in nodes:
            if isinstance(test, ast.Compare) and len(test.ops) == 1 and ast.unparse(test.comparators[0]) == arg.arg:
                typed.add(test)
                need = f"{new}, {new.lower()}"
                tests.append((test, f"{new.lower()}({ast.unparse(test.left)}, {arg.arg})"))
            if (
                isinstance(test, ast.Call)
                and ast.unparse(test.func) == old.lower()
                and len(test.args) == 2
                and ast.unparse(test.args[1]) == arg.arg
            ):
                tests.append((test, f"({ast.unparse(test.args[0])} {SIGNS[new]} {arg.arg})"))
        if tests:
            add("boundary", annotation, new, f"used {WORDS[new]} in place of {WORDS[old]}", need, tests)

    for n in nodes:
        if n in typed:
            continue
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in OPS:
            old = OPS[type(n.ops[0])]
            new = LIMIT[old]
            add(
                "boundary",
                n,
                f"({ast.unparse(n.left)} {SIGNS[new]} {ast.unparse(n.comparators[0])})",
                f"used {WORDS[new]} in place of {WORDS[old]}",
            )
        if isinstance(n, ast.BoolOp):
            old, new = ("and", "or") if isinstance(n.op, ast.And) else ("or", "and")
            for i in range(1, len(n.values)):
                parts = [f"({ast.unparse(x)})" for x in n.values]
                join = f" {old} ".join
                add("logic", n, f"({join(parts[:i])} {new} {join(parts[i:])})", f"used {new} in place of {old}")
        if isinstance(n, ast.If) and not n.orelse and isinstance(n.body[-1], (ast.Return, ast.Raise, ast.Continue)):
            condition = ast.unparse(n.test)
            description = {
                "len(own_crossings(chute)) > 0": "ignored a chute crossing itself",
                "chute.is_wet": "forgot the wet chute exception",
                "post in seen": "forgot to check for a repeated post",
                "frame == slide": "included the slide itself",
            }.get(condition, f"left out the case where {condition}")
            add("case", lone_guards.get(n, n), "", description)
        if isinstance(n, ast.For) and isinstance(n.iter, (ast.Attribute, ast.Call, ast.Name)):
            item = ast.unparse(n.target)
            noun = {
                "place": "vertex",
                "other": "neighbour",
                "at": "crossing",
                "over": "crossing",
                "(corner, turn)": "bend",
                "(one, next_one)": "segment",
            }.get(item, item)
            add("neighbour", n.iter, f"{ast.unparse(n.iter)}[1:]", f"missed the first {noun}")
        # Both follow Frame.posts. Only incoming keeps repeat mountings.
        if isinstance(n, ast.Attribute) and ast.unparse(n) == "post.carries":
            add("link", n, "incoming(post, Post.carries)", "counted each mounting instead of each frame", "incoming")
        if isinstance(n, ast.Call) and ast.unparse(n) == "incoming(post, Post.carries)":
            add("link", n, "post.carries", "counted each frame instead of each mounting")
        if isinstance(n, ast.Attribute) and n.attr in ("left", "right", "left_of", "right_of"):
            other = {"left": "right", "right": "left", "left_of": "right_of", "right_of": "left_of"}[n.attr]
            add("link", n, f"{ast.unparse(n.value)}.{other}", f"followed {other} instead of {n.attr}")
        if isinstance(n, ast.Subscript) and ast.unparse(n.slice) in ("0", "-1"):
            last = ast.unparse(n.slice) == "0"
            add(
                "end",
                n,
                f"{ast.unparse(n.value)}[{-1 if last else 0}]",
                "taken the last instead of the first" if last else "taken the first instead of the last",
            )
        if not isinstance(n, ast.Call):
            continue
        name = ast.unparse(n.func)
        if name in LIMIT:
            new = LIMIT[name]
            add("boundary", n.func, new, f"used {WORDS[new]} in place of {WORDS[name]}", new)
        if name in ("min", "max"):
            other = "min" if name == "max" else "max"
            add("extreme", n.func, other, f"taken the {other}imum instead of the {name}imum")
        if name == "Fail" and n.args:
            add("skip", n, f"Skip({ast.unparse(n.args[0])})", "skipped a failure", "Skip")
        if name == "check":
            add("skip", n, 'Skip("outside scope")', "skipped the check even on a failure", "Skip")
            if any(k.arg == "could_grow" for k in n.keywords):
                short = ast.Call(n.func, n.args, [k for k in n.keywords if k.arg != "could_grow"])
                add("unknown", n, ast.unparse(short), "counted a partial answer as complete")
            if len(n.args) > 1:
                for i in range(len(n.args)):
                    short = ast.Call(n.func, n.args[:i] + n.args[i + 1 :], n.keywords)
                    add("case", n, ast.unparse(short), f"left out check {i + 1}")
        if name in ("limit", "setting", "near", "near_if_covered") and n.args:
            amount = n.args[-1]
            if isinstance(amount, ast.Call) and ast.unparse(amount.func) in ("mm", "m", "meters"):
                other = "mm" if ast.unparse(amount.func) != "mm" else "meters"
                add(
                    "unit",
                    amount.func,
                    other,
                    "read metres as millimetres" if other == "mm" else "read millimetres as metres",
                    other,
                )
        if isinstance(n.func, ast.Attribute):
            attr = n.func.attr
            if attr in ("start", "end"):
                other = "end" if attr == "start" else "start"
                add("end", n, f"{ast.unparse(n.func.value)}.{other}()", f"used the {other} instead of the {attr}")
            if attr in ("knows", "knows_height"):
                add("unknown", n, "True", "assumed the survey was complete")
            if attr in ("lower_bound", "so_far"):
                add("unknown", n, ast.unparse(n.func.value), "taken a partial count as final")
            if attr == "count" and n.args and ast.unparse(n.args[0]) in ("'mm'", "'m'"):
                other = "m" if n.args[0].value == "mm" else "mm"
                add("unit", n.args[0], repr(other), f"counted in {other} instead of {n.args[0].value}")
    return sorted(result.values(), key=lambda s: (ORDER.index(s.kind), s.line))
