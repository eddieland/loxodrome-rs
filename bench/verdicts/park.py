"""Rehearse migration on the fixed 954d37f park. After make measures and lox check tests/park, run
uv run python -m bench.verdicts.park.

Only edits scratch copies. These are fixture-specific rewrites, including two helpers and the one joint check.
Keep the numeric survey and use the guard as a provisional skip reason. Neither change of intent is mechanical.
"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core

from bench.verdicts.lower import SENSE, lower

_PARK = Path("tests/park")
_IMPORTS = """from typing import Annotated
from loxodrome.rules import mm, meters
from bench.verdicts.surface import (
    rule, AtLeast, AtMost, Below, Band, Upper, Input, Nearest, Full, Result, Comparison,
    reading, lower_bound, search_lower_bound, Gap, Skip, emit, FinishEmissions, together
)
"""


def _parameter(call: ast.Call) -> ast.arg:
    kind = ast.unparse(call.func)
    name = ast.literal_eval(call.args[0])
    of = ast.unparse(call.args[-1]) if len(call.args) > 1 else "int"
    hint = f"{kind}[{of}]"
    if kind == "Input":
        hint = f"Annotated[{of}, Input]"
    elif of != "int":
        unit = name.rsplit("_", 1)[1]
        step = {"mm": "mm(1)", "m": "meters(1)"}.get(unit, f"{of}(1, {unit!r})")
        mode = (
            "Full" if any(k.arg == "exact" and ast.literal_eval(k.value) for k in call.keywords) else f"Nearest({step})"
        )
        end = f"Upper({ast.unparse(call.args[1])}), " if kind == "Band" else ""
        hint = f"Annotated[{hint}, {end}{mode}]"
    return ast.arg(name, ast.parse(hint, mode="eval").body)


def _upgrade(source: str) -> str:
    assert lower(source) == source
    tree = ast.parse(source)
    [fn] = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.decorator_list]
    [rule] = fn.decorator_list
    assert isinstance(rule, ast.Call)
    options = {k.arg: k.value for k in rule.keywords}
    limit = options["limit"]
    assert isinstance(limit, ast.Call)
    param = _parameter(limit)
    sense = SENSE[ast.unparse(limit.func)]
    rule.keywords = [k for k in rule.keywords if k.arg not in ("limit", "numbers")]
    fn.args.args.append(param)
    fn.returns = ast.Name("Result")
    if isinstance(numbers := options.get("numbers"), ast.List):
        for number in numbers.elts:
            assert isinstance(number, ast.Call)
            fn.args.args.append(_parameter(number))
        # The only joint check reads the secondary value first.
        match fn.body[-2:]:
            case [
                ast.Expr(ast.Call(ast.Name("also"), [key, extra])),
                ast.Return(ast.Call(ast.Name("Measured"), [main])),
            ]:
                assert ast.literal_eval(key) == fn.args.args[-1].arg == "max_end_mm"
                fn.body[-2:] = ast.parse(f"""
end = {ast.unparse(extra)}
start = {ast.unparse(main)}
return together(reading(start).at_most(max_start_mm), reading(end).at_most(max_end_mm))
""").body
            case _:
                raise ValueError("unrecognised joint check")

    finishes = "emit(" in source
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == "loxodrome.rules":
            n.names = [
                a for a in n.names if a.name not in (*SENSE, "rule", "emit", "Input", "Measured", "also", "setting")
            ]
        if isinstance(n, ast.FunctionDef) and n.name in ("_apron", "_crossing"):
            n.args.args.append(param)
            if n.name == "_apron":
                n.returns = ast.Name("Comparison")
        if isinstance(n, ast.If):
            for i, stmt in enumerate(n.body):
                if isinstance(stmt, ast.Raise) and isinstance(stmt.exc, ast.Call):
                    n.body[i] = ast.Return(ast.Call(ast.Name("Gap"), stmt.exc.args, []))
                if isinstance(stmt, ast.Return) and stmt.value and ast.unparse(stmt.value) == "Measured.nothing()":
                    stmt.value = ast.Call(ast.Name("Skip"), [ast.Constant(ast.unparse(n.test))], [])

    class Readings(ast.NodeTransformer):
        def visit_Call(self, node: ast.Call) -> ast.expr:
            match node:
                case ast.Call(ast.Name("setting"), [key, _]):
                    return ast.Name(ast.literal_eval(key))
                case ast.Call(ast.Name("_apron" | "_crossing")):
                    node.args.append(ast.Name(param.arg))
                case ast.Call(ast.Attribute(ast.Name("Measured"), "nothing")):
                    text = "FinishEmissions()" if finishes else 'Skip("no candidate")'
                    return ast.parse(text, mode="eval").body
                case ast.Call(ast.Attribute(ast.Call(ast.Name("Measured"), [v]), method), args):
                    if method in ("lower_bound", "so_far"):
                        word = "search_lower_bound" if method == "so_far" else method
                        return self.compare(ast.Call(ast.Name(word), [v, *args], []))
                case ast.Call(ast.Name("Measured"), [v]):
                    return self.compare(ast.Call(ast.Name("reading"), [v], []))
            self.generic_visit(node)
            return node

        def compare(self, value: ast.Call) -> ast.Call:
            return ast.Call(ast.Attribute(value, sense), [ast.Name(param.arg)], [])

    Readings().visit(tree)
    return _IMPORTS + ast.unparse(ast.fix_missing_locations(tree)) + "\n"


def _build(folder: Path) -> list[Path]:
    out = folder / "built"
    subprocess.run(["lox", "compile", _PARK, "--out", "built"], cwd=folder, check=True, stdout=subprocess.DEVNULL)
    return sorted(out.glob("*.wasm"))


def _judge(modules: list[Path], rows: Path, profile: Path | None) -> object:
    args = ["--budgets", str(_PARK / "budgets.toml")]
    if profile:
        args += ["--profile", str(profile)]
    paths = [modules[0].parent / "schema.json", rows, *modules, *(_PARK / "measures").glob("*.wasm")]
    report = json.loads(core.judge_files([*args, *map(str, paths)], {}, True))
    assert report.pop("builds") and not report["problems"] and not report["stopped"] and not report["tried"]["stopped"]
    return report


def main() -> None:
    """Build both sets from scratch and compare full reports except build identities."""
    Path("target").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="target", prefix="verdicts_") as work:
        before, after, typed = (
            Path(work).resolve().relative_to(Path.cwd()) / part for part in ("before", "after", "typed")
        )
        for folder in before, after:
            shutil.copytree(_PARK, folder / _PARK, ignore=shutil.ignore_patterns("*.rs", "*.ts", "__pycache__"))
        typed.mkdir()
        for path in sorted((before / _PARK / "rules").glob("*.py")):
            (typed / path.name).write_text(_upgrade(path.read_text()))
        files = sorted(typed.glob("*.py"))
        subprocess.run(["mypy", "--strict", "bench/verdicts/probes.py", *files], check=True)
        for file in files:
            (after / _PARK / "rules" / file.name).write_text(lower(file.read_text()))
        old, new = _build(before), _build(after)
        assert len(old) == len(new) == 32
        same = sum(a.read_bytes() == b.read_bytes() for a, b in zip(old, new, strict=True))
        print(f"{same}/{len(files)} identical modules")
        runs = 0
        for rows in sorted(_PARK.glob("*.json")):
            for profile in (None, _PARK / "room.toml", _PARK / "room-unknown.toml"):
                assert _judge(old, rows, profile) == _judge(new, rows, profile), (rows, profile)
                runs += 1
        print(f"{runs} matching reports including passes and trials")


if __name__ == "__main__":
    main()
