"""Build the requested rule with line information and explain one key."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from loxodrome.rules import build, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use, printed

Record = dict[str, Any]


def run(args: argparse.Namespace) -> int:
    """Keep the map, rule and profile together through all three presentations."""
    from .text import lines

    use = build._relative(args.use)
    if use.is_file() and use.parent.name == "rules":
        args.rule, use = use, use.parent.parent
    if args.rule and use == Path(".") and args.rule.parent.name == "rules":
        use = build._relative(args.rule.parent.parent)
    if not (use / "schema.toml").is_file():
        raise SchemaError(f"{use} has no schema.toml")
    rows = build._map(use, args.map, "explain")
    assert rows is not None
    if args.profile and not args.profile.is_file():
        raise SchemaError(f"there is no profile {args.profile}")
    if args.make and (use / "measures/Cargo.toml").is_file():
        build._make("own-measures", f"use={use}")
    try:
        result = explain(args.key, use, rows, args.profile, args.rule, args.make)
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None
    if args.html:
        from .page import page

        args.html.write_text(page(result), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) if args.json else "\n".join(lines(result)))
    return {"refused": 3, "stopped": 1}.get(result["status"], 0)


def explain(
    key: str, use: Path, rows: Path, profile: Path | None = None, rule: Path | None = None, make: bool = False
) -> Record:
    """Return the same evidence for text, JSON and the page."""
    selected, ids = _parts(key)
    schema = use / "schema.toml"
    layout = printed("layout", schema)
    raw = rows.read_text(encoding="utf-8")
    files: Record = {"schema": _source(schema)}
    if profile:
        files["profile"] = _source(profile)
    modules: list[bytes] = []
    times = 1
    if not selected.startswith("schema."):
        built = _build(use, selected, rule, make)
        if built:
            source, module = built
            beside = source.with_suffix(".toml")
            override = beside if source.suffix == ".wasm" else Path("target/try", use, beside.name)
            if override.is_file():
                files["override"] = files["rule"] = _source(override)
            elif source.suffix != ".wasm" and beside.is_file():
                files["rule"] = _source(beside)
            times = core.budgets(str(use / "budgets.toml")).get(selected, (1, ""))[0]
            modules = [module] + [p.read_bytes() for p in sorted((use / "measures").glob("*.wasm"))]
    sources = json.dumps(files)

    def judge(snapshot: str) -> Record:
        one: Record = json.loads(core.explain(layout, snapshot, key, modules, sources, times))
        return one

    result = judge(raw)
    result.update(format=1, key=key, map=str(rows), profile=str(profile) if profile else None)
    if result["status"] not in ("refused", "schema", "unknown_rule", "stopped"):
        from .facts import complete

        data, kinds = json.loads(raw), json.loads(layout)
        complete(result, ids, data, kinds)
        if result["status"] == "gap" and len(result["occurrences"]) == 1:
            _alternatives(result["occurrences"][0], data, kinds, judge)
    return result


def _alternatives(answer: Record, data: Record, layout: Record, judge: Callable[[str], Record]) -> None:
    """Try one missing flag or small choice on copies. Other jobs can still stop the rule."""
    if answer["gap"]["reason"] != "missing_value":
        return
    missing = answer["missing"]
    if "row" not in missing or "property" not in missing:
        return
    table, name, index = missing["kind"], missing["property"], missing["row"] - 1
    row = data[table][index]
    if name in row:
        return
    kinds = {k["name"]: k for k in layout["kinds"]}
    for kind in (table, *kinds[table]["is"]):
        for column in kinds[kind]["properties"]:
            if column["name"] != name:
                continue
            values = [False, True] if column["type"] == "bool" else list(column.get("choices") or [])
            if not values or len(values) > 4:
                return
            if column["optional"]:
                values.append(None)
            outcomes = []
            for value in values:
                changed = data[table].copy()
                changed[index] = {**row, name: value}
                trial = judge(json.dumps({**data, table: changed}))
                outcome = {"value": value, "status": trial["status"]}
                if trial["status"] == "gap":
                    outcome["reason"] = trial["occurrences"][0]["gap"]["reason"]
                if trial["status"] == "stopped":
                    outcome["why"] = trial["why"]
                outcomes.append(outcome)
            answer["alternatives"] = outcomes
            return


def _parts(key: str) -> tuple[str, list[str]]:
    # Reserved characters in an id are decoded exactly once, after splitting.
    identity, mark, station = key.partition("#")
    judged, emit, targets = identity.partition("@")
    if "@" in targets or (mark and (not emit or not re.fullmatch(r"[0-9]+(?::-?[0-9]+:-?[0-9]+)?", station))):
        raise SchemaError("give a comparison key with its exact @target and #station")
    rule, *ids = judged.split("/")
    if emit:
        ids.extend(targets.split("/"))
    if not rule or not ids or re.search("%(?!25|2F|40|23)", identity):
        raise SchemaError("give a key such as post.near/L/R, escaping %, /, @ and # inside ids")
    return unquote(rule), list(map(unquote, ids))


def _source(path: Path) -> Record:
    return {"file": str(path), "text": path.read_text(encoding="utf-8")}


def _build(use: Path, selected: str, rule: Path | None, make: bool) -> tuple[Path, bytes] | None:
    work = Path("target/explain", use)
    work.mkdir(parents=True, exist_ok=True)
    if rule:
        files = [rule if rule.suffix == ".wasm" else build._relative(rule)]
    else:
        binaries = sorted((use / "rules").glob("*.wasm"))
        try:
            files = build._rules(use)
        except SchemaError:
            if not binaries:
                raise
            files = []
        files += binaries
        # A matching filename is only a hint. Always check the declared id.
        files.sort(key=lambda p: (p.stem != selected.replace(".", "_"), p.suffix not in (".py", ".wasm")))
    skipped = False
    for file in files:
        if not file.is_file():
            raise SchemaError(f"there is no rule {file}")
        base = work / file.name
        module = Path(f"{base}.wasm")
        if file.suffix == ".wasm":
            module = file
        elif file.parent != use / "rules":
            raise SchemaError(f"give a source in {use / 'rules'}")
        elif file.suffix == ".py":
            loaded = Use(use, file).rule(str(file))
            if loaded.rule.id != selected:
                continue
            if build._compile(use, file, base, module, True, explain=True):
                raise SchemaError(f"could not compile {file}")
        elif file.suffix in (".rs", ".ts"):
            if not make:
                skipped = True
                continue
            if not rule and not file.with_suffix(".toml").is_file():
                continue
            subprocess.run(
                [
                    "make",
                    "-s",
                    "--no-print-directory",
                    "foreign-lines",
                    f"rule={file}",
                    f"profiling={work}",
                    "explain=1",
                ],
                check=True,
                stdout=sys.stderr,
            )
        else:
            raise SchemaError("give a .py, .rs, .ts or .wasm rule")
        data = module.read_bytes()
        declaration = json.loads(core.rule_section(data))
        if not isinstance(declaration, dict) or not isinstance(declaration.get("rule"), dict):
            raise SchemaError(f"{file} has no rule declaration")
        if declaration["rule"].get("id") == selected:
            return file, data
    if skipped and (rule or not any(f.suffix in (".py", ".wasm") for f in files)):
        raise SchemaError("use make explain in a checkout or pass a compiled .wasm rule")
    return None
