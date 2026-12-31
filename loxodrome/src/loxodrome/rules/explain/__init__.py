"""Build the requested rule with line information and explain one key."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import unquote

from loxodrome.rules import build, core, settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import Use, declared_id, printed, shared

Record = dict[str, Any]


def run(args: argparse.Namespace) -> int:
    """Keep the map, rule and profile together through all three presentations."""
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
    try:
        result = explain(args.key, use, rows, args.profile, args.rule, args.make, args.report)
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None
    return _output(args, result)


def kept(args: argparse.Namespace, path: Path, saved: core.Kept) -> int:
    """Observe the compiled comparison without invoking the source tools."""
    selected, ids = _parts(args.key)
    result = json.loads(saved.explain(selected, args.key, None))
    result.update(format=1, key=args.key, map=str(path), profile="kept profile" if saved.profile else None)
    if result["status"] not in ("refused", "schema", "unknown_rule"):
        source = json.loads(saved.snapshot or "{}")
        data, ordinals = source["rows"], source["ordinals"]

        def change(rows: str) -> Record:
            changed = json.dumps({**source, "rows": json.loads(rows)})
            answer: Record = json.loads(saved.explain(selected, args.key, changed))
            return answer

        _details(result, ids, data, saved.schema, change)
        for answer in result.get("occurrences", []):
            for item in [*answer["things"], answer.get("missing", {})]:
                if item.get("id") in ordinals:
                    item["row"] = ordinals[item["id"]]
        for row in result.get("stop", {}).get("rows", []):
            if row.get("id") in ordinals:
                row["row"] = ordinals[row["id"]]
    return _output(args, result)


def _output(args: argparse.Namespace, result: Record) -> int:
    from .text import lines

    if args.html:
        from .page import page

        args.html.write_text(page(result), encoding="utf-8")
    if args.structured:
        args.result = result
    else:
        print(
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) if args.json else "\n".join(lines(result))
        )
    return {"refused": 3, "stopped": 1}.get(result["status"], 0)


def explain(
    key: str,
    use: Path,
    rows: Path,
    profile: Path | None = None,
    rule: Path | None = None,
    make: bool = False,
    report: Path | None = None,
) -> Record:
    """Return the same evidence for text, JSON and the page."""
    selected, ids = _parts(key)
    previous: Record = {}
    if report:
        saved = json.loads(report.read_text(encoding="utf-8"))
        if not isinstance(saved, dict) or not isinstance(saved.get("builds", {}), dict):
            raise SchemaError(f"{report} is not a judge report")
        previous = saved.get("builds", {}).get(selected, {})
        if not isinstance(previous, dict):
            raise SchemaError(f"invalid build for {selected} in {report}")
    current: Record = {}
    use = build._relative(use)
    raw = rows.read_text(encoding="utf-8")
    files: Record = {}
    lines: list[int] = []
    if profile:
        files["profile"] = _source(profile)
    modules: list[bytes] = []
    times = 1
    # Layout, rule and measurements must describe the same edition. Read
    # them all before releasing this invocation's private working tree.
    with TemporaryDirectory(prefix="lox_explain_") as temp, redirect_stdout(sys.stderr):
        builds = Builds(Path(temp).resolve())
        folder = use
        built, left = None, []
        if not selected.startswith("schema."):
            if rule is None or rule.suffix != ".wasm":
                builds.stage(use, measures=make, partial=True)
                folder = builds.root / use
            built, left = _build(builds, use, selected, rule, make)
        layout = printed("layout", folder / "schema.toml")
        files["schema"] = _source(folder / "schema.toml", use / "schema.toml")
        if built:
            source, module = built
            beside = source.with_suffix(".toml")
            override = beside if source.suffix == ".wasm" else Path("target/try", use, beside.name)
            if override.is_file():
                files["override"] = files["rule"] = _source(override)
            elif source.suffix != ".wasm":
                author = settings.read(builds.root / source)
                lines = author.lines
                files["rule"] = {"file": str(author.path.relative_to(builds.root)), "text": author.text}
            times = core.budgets(str(folder / "budgets.toml")).get(selected, (1, ""))[0]
            if report:
                current["version"] = json.loads(core.rule_section(module))["rule"]["version"]
                if source.suffix == ".wasm":
                    current["module"] = core.digest(module)
                else:
                    current["source"] = core.digest((builds.root / source).read_bytes())
                    if previous.get("module"):
                        current["module"] = core.digest(builds.plain(source, times))
            modules = [module] + [p.read_bytes() for p in sorted((folder / "measures").glob("*.wasm"))]
    sources = json.dumps(files)

    def location(item: Record) -> Record:
        if lines and item.get("layer") == "rule" and "line" in item:
            item["line"] = lines[item["line"] - 1]
        return item

    def judge(snapshot: str) -> Record:
        one: Record = json.loads(core.explain(layout, snapshot, key, modules, sources, times), object_hook=location)
        return one

    result = judge(raw)
    result.update(format=1, key=key, map=str(rows), profile=str(profile) if profile else None)
    if left:
        result["left_out"] = _left_out(left, make)
    if report and current:
        result["build"] = current
        changed = [k for k in current if previous.get(k) is not None and current[k] != previous[k]]
        if changed:
            result["warning"] = f"{report} used a different build of {selected} ({', '.join(changed)})."
        elif not previous:
            result["warning"] = f"{report} has no recorded build for {selected}."
    if result["status"] != "refused":
        _details(result, ids, json.loads(raw), layout, judge)
    return result


def _details(result: Record, ids: list[str], data: Record, layout: str, judge: Callable[[str], Record]) -> None:
    if "stop" in result and "example" not in result["stop"]:
        for row in result["stop"]["rows"]:
            for i, item in enumerate(data.get(row["kind"]) or [], 1):
                if isinstance(item, dict) and item.get("id") == row["id"]:
                    row.update(row=i, values={k: v for k, v in item.items() if k != "id"})
                    break
    if result["status"] not in ("refused", "schema", "unknown_rule", "stopped"):
        from .facts import complete

        kinds = json.loads(layout)
        complete(result, ids, data, kinds)
        if result["status"] == "gap" and len(result["occurrences"]) == 1:
            _alternatives(result["occurrences"][0], data, kinds, judge)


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
            values: list[Any] = [False, True] if column["type"] == "bool" else list(column.get("choices") or [])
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


def _source(path: Path, original: Path | None = None) -> Record:
    return {"file": str(original or path), "text": path.read_text(encoding="utf-8")}


def _left_out(files: list[Path], make: bool) -> Record:
    """Nobody can know the id of a rule without its module, so an answer has to name it."""
    names = sorted(map(str, files))
    it, one = ("it", "It") if len(names) == 1 else ("them", "One")
    how = (
        f"make could not build {it}."
        if make
        else "The wheel compiles Python rules. For Rust or TypeScript use make in a checkout."
    )
    why = f"This answer leaves {it} out. {one} could be another rule with this id. {how}"
    return {"files": names, "why": f"Not compiled: {', '.join(names)}. {why}"}


def _look_at(
    builds: Builds, use: Path, taken: dict[Path, Path], selected: str, make: bool
) -> tuple[list[Path], list[Path]]:
    """Look at every rule that judge takes. Return those with this id, and those that say none."""
    named, left = [], []
    python = _python(builds, use) if any(rule.suffix == ".py" for rule in taken) else {}
    for rule, file in sorted(taken.items(), key=lambda pair: pair[1]):
        name = python.get(file) if file.suffix == ".py" else _id(builds, file, make)
        # A rule in Python that does not load can still be the one that was asked for.
        if name == selected or (name is None and file.suffix == ".py" and declared_id(file) == selected):
            named.append(file)
        elif name is None:
            left.append(rule)
    return named, left


def _python(builds: Builds, use: Path) -> dict[Path, str]:
    """The ids of the rules in Python that load, and on standard error why others do not."""
    errors: dict[Path, str] = {}
    try:
        # Not there yet if the chosen rule is a module.
        builds.stage(use, measures=False, partial=True)
        with builds.inside():
            ids = Use.collect(use, errors).ids
    except (SchemaError, OSError, ValueError) as wrong:
        print(wrong, file=sys.stderr)
        return {}
    # Those that only share an id do load.
    twins = shared(ids)
    broken = {file: why for file, why in errors.items() if why != twins.get(file)}
    for file, why in broken.items():
        print(f"{file}: left out: {why}", file=sys.stderr)
    return {file: name for file, name in ids.items() if file not in broken}


def _id(builds: Builds, file: Path, make: bool) -> str | None:
    """The id that the module of this rule says. Measurements say an empty one."""
    if file.suffix != ".wasm" and not make:
        return None
    try:
        module = builds.module(file, explain=True)
        if file.suffix == ".wasm" and core.measures_in(module)[1]:
            return ""
        name = json.loads(core.rule_section(module))["rule"]["id"]
        return name if isinstance(name, str) else None
    except (SchemaError, OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        return None


def _build(
    builds: Builds, use: Path, selected: str, rule: Path | None, make: bool
) -> tuple[tuple[Path, bytes] | None, list[Path]]:
    """The rule with its module, and the rules that nobody could look at."""
    # With make a chosen rule is the only one that is built.
    taken = {} if rule and make else build.judged(use, make=make, allow_empty=bool(rule))
    named, left = _look_at(builds, use, taken, selected, make)
    if rule:
        files = [rule if rule.suffix == ".wasm" else build._relative(rule)]
    elif len(named) > 1:
        raise SchemaError(
            f"The id {selected} is not clear because {', '.join(map(str, named[:-1]))} and {named[-1]} share it. "
            "Choose one with --rule FILE."
        )
    else:
        # With make the error of a build is worth more than an unknown rule.
        files = named or (left if make else [])
    for file in files:
        if not file.is_file():
            raise SchemaError(f"there is no rule {file}")
        if file.suffix != ".wasm" and file.parent != use / "rules":
            raise SchemaError(f"give a source in {use / 'rules'}")
        if file.suffix == ".py":
            with builds.inside():
                if Use(use, file).rule(str(file)).rule.id != selected:
                    continue
        elif file.suffix in (".rs", ".ts"):
            if not make:
                raise SchemaError("use make explain in a checkout or pass a compiled .wasm rule")
            if not rule and not settings.read(file).path.is_file():
                continue
        data = builds.module(file, explain=True)
        declaration = json.loads(core.rule_section(data))
        if not isinstance(declaration, dict) or not isinstance(declaration.get("rule"), dict):
            raise SchemaError(f"{file} has no rule declaration")
        if declaration["rule"].get("id") == selected:
            return (file, data), left
    return None, left
