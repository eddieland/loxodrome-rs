"""Capture a whole judgement and write a single offline inspection file."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import zlib
from collections.abc import Iterable
from html import escape, unescape
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.brand import FAVICON, TITLE_MARK_SVG, palette
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.files import Files, module_id
from loxodrome.rules.folder import Folder
from loxodrome.rules.load import shared

from .data import Record, snapshot


def write(
    args: argparse.Namespace,
    use: Path,
    layout: Path,
    rows: Path,
    table: Files,
    batch: Folder,
    rules: list[Path],
    modules: list[Path],
    flags: list[str],
    measures: list[Path],
    sources: dict[str, str],
) -> int:
    """Use the same compiled files and exit codes as judge, including on refusal."""
    from loxodrome.rules.keep import separate

    from . import louvre

    louvre.check_options(args)
    inputs = [layout, rows, use / "budgets.toml", args.report, args.profile, *measures]
    separate(args.out, use, rules + modules, inputs, "report")
    unbuilt = batch.stopped()
    rules = [rule for rule in rules if rule not in batch.errors]
    for module in modules:
        # The host would name it after the work.
        try:
            module.read_bytes()
        except OSError as error:
            unbuilt.append({"file": str(module), "rule": None, "why": str(error)})
            print(f"{module}: set aside: {error}", file=sys.stderr)
    shared, ids = _shared(table, rules, modules)
    for entry in shared:
        print(f"{entry['file']}: set aside: {entry['why']}", file=sys.stderr)
    stopped = sorted([*unbuilt, *shared], key=lambda entry: str(entry["file"]))
    aside = {entry["file"] for entry in stopped}
    left = table.left_out({**ids, **{file: batch.ids.get(file, "") for file in batch.errors}})
    if left:
        print("Warning · " + left["why"], file=sys.stderr)
    modules = [module for rule, module in zip(rules, modules, strict=True) if rule in ids and str(rule) not in aside]
    files = [*flags, "--", *map(str, [layout, rows, *modules, *measures])]
    saved = _read(args.report) if args.report else None
    passes = "passed" in saved if saved is not None else args.record_passes
    if saved is not None:
        if "skipped" in saved and not args.record_skips:
            files = ["--record-skips", *files]
        elif "skipped" not in saved and args.record_skips:
            raise SchemaError("This report was saved without --record-skips.")
    try:
        run = json.loads(core.judge_files(files, sources, passes))
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None
    raw = rows.read_bytes()
    digest = core.digest(raw)
    if run.setdefault("map_digest", digest) != digest:
        raise SchemaError("The map changed while it was being judged. Run the report again.")
    if not run["problems"]:
        run["stopped"][:0] = stopped
    if saved is not None:
        _check(saved, run)
    refused = bool(run["problems"])
    schema = json.loads(layout.read_bytes())
    declared = {} if refused else _declarations((p.read_bytes() for p in modules), run["builds"])
    data = snapshot(run, schema, {} if refused else json.loads(raw), declared)
    data.update(name=rows.stem, profile=args.profile.name if args.profile else "", time=args.time)
    if left:
        data["left_out"] = left
    return _finish(args, data, run)


def _shared(table: Files, rules: list[Path], modules: list[Path]) -> tuple[list[Record], dict[Path, str]]:
    """Rules that share an id, as judge sets them aside, and the ids of all but the old modules of a rule here."""
    ids = {rule: module_id(module) or "" for rule, module in zip(rules, modules, strict=True)}
    taken = set(table.taken().values())
    names = {ids[rule] for rule in ids if rule in taken} - {""}
    ids = {rule: name for rule, name in ids.items() if rule in taken or name not in names}
    reasons = shared({rule: name for rule, name in sorted(ids.items()) if name})
    return [{"file": str(rule), "rule": ids[rule], "why": why} for rule, why in sorted(reasons.items())], ids


def kept(args: argparse.Namespace, path: Path, saved: core.Kept, run: Record) -> int:
    """Draw only live rows. The original ordinals include rejected rows and edits."""
    from . import louvre

    louvre.check_options(args)
    if args.record_skips and "skipped" not in run:
        raise SchemaError("This run was kept without --record-skips.")
    if args.record_passes and "passed" not in run:
        raise SchemaError("This run was kept without --record-passes.")
    source = json.loads(saved.snapshot or "{}")
    rules = {} if run["problems"] else _declarations(saved.modules, run["builds"])
    data = snapshot(run, json.loads(saved.schema), source.get("rows", {}), rules, source.get("ordinals", {}))
    data.update(name=path.stem, profile="kept profile" if saved.profile else "", time=args.time)
    return _finish(args, data, run)


def _finish(args: argparse.Namespace, data: Record, run: Record) -> int:
    """Write the offline inspection before fitting a copy for an explicit publish."""
    from . import louvre

    args.out.write_bytes(page(data))
    args.result = dict(
        file=str(args.out), findings=len(run["findings"]), stopped=run["stopped"], problems=run["problems"]
    )
    if "left_out" in data:
        args.result["left_out"] = data["left_out"]
    status = 3 if run["problems"] else 1 if run["stopped"] else 4 if run["findings"] else 0
    return louvre.send(args, data, status) if args.to == "louvre" else status


def page(data: Record, *, embedded: bool = False, pack: bool = False) -> bytes:
    """Keep all input in one inert text node. Both hashes cover only packaged sources."""
    style = palette() + _join("report.css", "list.css", "table.css", "map.css")
    script = _join("report.js", "plan.js", "list.js", "table.js", "map.js")
    if not embedded:
        style += "\n" + _join("sheet.css")
        script += "\n" + _join("sheet.js")
    script = '"use strict";\n(async () => {\n' + script + "\n})();\n"
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False, sort_keys=True)
    packed = pack or len(payload) > 3_000_000
    if packed:
        payload = _base64(zlib.compress(payload.encode()))
    policy = (
        "default-src 'none'; base-uri 'none'; form-action 'none'; img-src data:; "
        f"style-src {_hash(style)}; script-src {_hash(script)}"
    )
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(data["name"])} · Inspection</title>{FAVICON}
<style>{style}</style>
<body class="table"{" data-embedded" if embedded else ""}>
<noscript>Enable JavaScript to read this inspection.</noscript>
<template id="mark">{TITLE_MARK_SVG}</template>
<template id="snapshot" data-packed="{int(packed)}">{escape(payload, quote=False)}</template>
<script>{script}</script>
</body>
</html>
""".encode()


def read_snapshot(file: Path) -> Record:
    """Read the embedded data from a trusted HTML report without running scripts.

    Pass the saved file path. The result contains the run and the data
    selected for display. An invalid report raises SchemaError. File
    access errors propagate as OSError.
    """
    match = re.search(r'<template id="snapshot" data-packed="([01])">(.*?)</template>', file.read_text("utf-8"), re.S)
    if match:
        packed, payload = match.groups()
        try:
            data = json.loads(zlib.decompress(base64.b64decode(payload)) if packed == "1" else unescape(payload))
            if isinstance(data, dict) and "name" in data and "run" in data:
                return data
        except (ValueError, zlib.error):
            pass
    raise SchemaError("Give an HTML file written by lox report.")


def _read(file: Path) -> Record:
    try:
        saved = json.loads(file.read_bytes())
        if isinstance(saved, dict) and isinstance(saved.get("builds"), dict):
            cli = saved.get("cli", {})
            if not isinstance(cli, dict):
                raise SchemaError("Invalid report metadata. Save lox --json judge again.")
            if cli.get("page"):
                raise SchemaError("This report is a page. Save lox judge with --json --full first.")
            saved.pop("cli", None)
            saved.pop("unmeasured", None)
            saved.pop("left_out", None)
            return saved
    except ValueError:
        pass
    raise SchemaError("Give a JSON report from lox judge with its recorded builds.")


def _check(saved: Record, run: Record) -> None:
    if saved.get("map_digest", run["map_digest"]) != run["map_digest"]:
        raise SchemaError("The saved run belongs to a different map.")
    if saved["builds"] != run["builds"]:
        raise SchemaError("The saved run used different rule builds. Use the original folder and map.")
    # Older reports carry no map identity. Compare every occurrence as well,
    # including repeated keys, stops, trial results and profile notes.
    if {**saved, "map_digest": run["map_digest"]} != run:
        raise SchemaError("The saved results do not match this map and profile.")


def _declarations(modules: Iterable[bytes], builds: Record) -> Record:
    rules = {}
    for module in modules:
        try:
            rule = json.loads(core.rule_section(module))["rule"]
        except (ValueError, KeyError):
            continue  # The host reports a module it couldn't open under stopped.
        name = rule["id"]
        if builds.get(name, {}).get("module") != core.digest(module):
            continue
        rules[name] = {
            "text": rule.get("text", ""),
            "sense": {
                n["name"]: n["stricter"]
                for n in [*([rule["limit"]] if "limit" in rule else []), *rule.get("numbers", [])]
            },
        }
    return rules


def _join(*names: str) -> str:
    return "\n".join(Path(__file__).with_name(name).read_text(encoding="utf-8") for name in names)


def _base64(content: bytes) -> str:
    return base64.b64encode(content).decode("ascii")


def _hash(text: str) -> str:
    return "'sha256-" + _base64(hashlib.sha256(text.encode()).digest()) + "'"
