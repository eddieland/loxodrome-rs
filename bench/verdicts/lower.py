"""Study only. Translate the direct parameter and return forms in the park without importing a rule.

Run `python bench/verdicts/lower.py < rule.py` and give the result to the usual Python tools.
Use the declarations in surface.pyi for mypy first. No aliases, rebinding or arbitrary Python.
"""

from __future__ import annotations

import ast
import sys

SENSE = {"AtMost": "at_most", "AtLeast": "at_least", "Below": "below", "Above": "above", "Band": "outside"}
_IMPORTS = "rule, Measured, also, setting, NoVerdict, emit, Input, " + ", ".join(SENSE)


def _expr(source: str) -> ast.expr:
    return ast.parse(source, mode="eval").body


def _declare(arg: ast.arg) -> tuple[str, str]:
    """Read only a closed set of spellings. Never evaluate metadata."""
    name = arg.arg
    hint = arg.annotation
    meta: list[ast.expr] = []
    match hint:
        case ast.Subscript(ast.Name("Annotated"), ast.Tuple([base, *items])):
            hint, meta = base, items
    match hint, meta:
        case ast.Name(of), [ast.Name("Input")]:
            return "Input", f"Input({name!r}, {of})"
        case ast.Subscript(ast.Name(kind), ast.Name(of)), _ if kind in SENSE:
            pass
        case _:
            raise ValueError(f"unsupported parameter {name}")

    keys = repr(name)
    if kind == "Band":
        match meta:
            case [ast.Call(ast.Name("Upper"), [ast.Constant(str() as upper)], []), *rest]:
                keys, meta = f"{keys}, {upper!r}", rest
            case _:
                raise ValueError("give both band ends")
    if of == "int" and not meta:
        return kind, f"{kind}({keys})"
    unit = name.rsplit("_", 1)[-1]
    step = {"mm": "mm(1)", "m": "meters(1)"}.get(unit, f"{of}(1, {unit!r})")
    if of == "int" or len(meta) != 1 or ast.unparse(meta[0]) not in ("Full", f"Nearest({step})"):
        raise ValueError(f"{name} needs Full or one written unit")
    return kind, f"{kind}({keys}, {of}, exact={ast.unparse(meta[0]) == 'Full'})"


class _Body(ast.NodeTransformer):
    """Translate readings while leaving comparison, selection and reporting to the engine."""

    def __init__(self, args: list[ast.arg]) -> None:
        self.inputs: dict[str, str] = {}
        self.limits: list[tuple[str, str]] = []
        self.declarations: list[str] = []
        for arg in args:
            kind, call = _declare(arg)
            self.declarations.append(call)
            if kind == "Input":
                self.inputs[arg.arg] = call.replace("Input(", "setting(")
            else:
                self.limits.append((arg.arg, SENSE[kind]))
        if not self.limits or args[0].arg in self.inputs:
            raise ValueError("need a primary limit")

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id in self.inputs and isinstance(node.ctx, ast.Load):
            return _expr(self.inputs[node.id])
        return node

    def visit_Return(self, node: ast.Return) -> ast.stmt | list[ast.stmt]:
        match node.value:
            case ast.Call(ast.Name("Gap"), [reason, subject], []):
                return ast.Raise(ast.Call(ast.Name("NoVerdict"), [reason, subject], []), None)
            case ast.Call(ast.Name("Skip"), [ast.Constant(str() as why)], []) if why.strip():
                return ast.Return(_expr("Measured.nothing()"))
            case ast.Call(ast.Name("Skip")):
                raise ValueError("give a nonempty literal reason")
            case ast.Call(ast.Name("FinishEmissions"), [], []):
                return ast.Return(_expr("Measured.nothing()"))

        # Only combine already evaluated locals. In particular, keep the order of missing reads.
        extra: list[ast.stmt] = []
        for call in ast.walk(node):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "together":
                if len(call.args) != len(self.limits) or call.keywords:
                    raise ValueError("give all limits once in declaration order")
                for part, (name, sense) in zip(call.args, self.limits, strict=True):
                    match part:
                        case ast.Call(
                            ast.Attribute(ast.Call(ast.Name("reading"), [ast.Name(v)], []), op), [ast.Name(key)], []
                        ) if (key, op) == (name, sense):
                            if key != self.limits[0][0]:
                                extra.append(ast.Expr(_expr(f"also({key!r}, {v})")))
                        case _:
                            raise ValueError(f"expected reading(local).{sense}({name})")
                call.args = call.args[:1]
        if len(extra) + 1 != len(self.limits):
            raise ValueError("missing joint reading")
        self.generic_visit(node)
        return [*extra, node]

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        match node:
            case ast.Call(ast.Name("together"), [primary], []):
                return primary
            case ast.Call(ast.Attribute(ast.Call(ast.Name(form), [value, *args], []), sense), [ast.Name(key)], []) if (
                form in ("reading", "lower_bound", "search_lower_bound")
            ):
                if (key, sense) != self.limits[0]:
                    raise ValueError("wrong primary limit or direction")
                measured = ast.Call(ast.Name("Measured"), [value], [])
                if form == "reading" and not args:
                    return measured
                if form == "search_lower_bound" and not args:
                    return ast.Call(ast.Attribute(measured, "so_far"), [], [])
                if form == "lower_bound" and len(args) == 2:
                    return ast.Call(ast.Attribute(measured, "lower_bound"), args, [])
                raise ValueError("invalid bound")
        return node


def lower(source: str) -> str:
    """Convert a study rule to ordinary source. Leave all existing rules byte for byte alone."""
    tree = ast.parse(source)
    imports = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "bench.verdicts.surface"]
    if not imports:
        return source
    [fn] = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.decorator_list]
    [rule] = fn.decorator_list
    if not isinstance(rule, ast.Call) or ast.unparse(rule.func) != "rule":
        raise ValueError("expected @rule")
    subjects = 2 if any(k.arg == "each" for k in rule.keywords) else 1
    body = _Body(fn.args.args[subjects:])
    del fn.args.args[subjects:]
    first, *rest = body.declarations
    rule.keywords.append(ast.keyword("limit", _expr(first)))
    if rest:
        rule.keywords.append(ast.keyword("numbers", _expr(f"[{', '.join(rest)}]")))
    fn.returns = ast.Name("Measured")
    # The park passes the primary handle as the final argument to two local helpers.
    key = body.limits[0][0]
    for helper in tree.body:
        if not isinstance(helper, ast.FunctionDef) or helper is fn or not helper.args.args:
            continue
        if helper.args.args[-1].arg != key:
            continue
        helper.args.args.pop()
        if isinstance(helper.returns, ast.Name) and helper.returns.id == "Comparison":
            helper.returns.id = "Measured"
        for call in ast.walk(fn):
            if isinstance(call, ast.Call) and ast.unparse(call.func) == helper.name:
                if not call.args or ast.unparse(call.args[-1]) != key:
                    raise ValueError("pass the declared limit to the helper")
                call.args.pop()
        body.visit(helper)
    body.visit(fn)
    tree.body[tree.body.index(imports[0])] = ast.parse(f"from loxodrome.rules import {_IMPORTS}").body[0]
    return ast.unparse(ast.fix_missing_locations(tree)) + "\n"


if __name__ == "__main__":
    sys.stdout.write(lower(sys.stdin.read()))
