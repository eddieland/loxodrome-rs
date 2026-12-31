"""Keep a whole judgement. The engine owns the format. The wheel supplies zlib."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
import zlib
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.run import Judge, Map, _source_ids

_Build = tuple[str, bytes, str | None, str]


def keep(
    path: Path | str, on: Map, judges: Iterable[Judge], *, record_passes: bool = False, record_skips: bool = False
) -> dict[str, Any]:
    """Compile these trusted judges and save a fresh sandboxed judgement of the open map.

    Supply judges on the same schema and profile. Returns the whole report.
    Raises SchemaError if a rule cannot be compiled or the inputs no longer fit.
    """
    rules = list(judges)
    profile = rules[0]._profile if rules else ""
    folder = on.schema.folder
    budget = folder / "budgets.toml"
    measures = sorted(folder.glob("measures/*.wasm"))
    separate(Path(path), folder, [judge.rule.file for judge in rules], [budget, *measures])
    modules: list[_Build] = []
    try:
        times = core.budgets(str(budget))
        with TemporaryDirectory() as tmp:
            for judge in rules:
                rule = judge.rule
                if judge._layout != on.schema.layout or judge._profile != profile:
                    raise SchemaError("Give judges with the same schema and profile for one kept run.")
                if (
                    rule.source != core.digest(rule.file.read_bytes())
                    or times.get(rule.rule.id, (1, ""))[0] != rule.times
                ):
                    raise SchemaError(f"Reload {rule.file} after changing the rule or its budget.")
                said, module = Path(tmp, "rule.json"), Path(tmp, "rule.wasm")
                said.write_text(rule.for_compiler(judge._section), encoding="utf-8")
                inputs = ["--kinds", on.schema.module.__name__, str(rule.file)]
                if core.command("compile", [*inputs, str(said), str(module), str(rule.times)]):
                    raise SchemaError(f"Could not compile {rule.file} for replay.")
                modules.append((rule.file.with_suffix(".wasm").name, module.read_bytes(), rule.source, judge._override))
        for measure in measures:
            modules.append((measure.name, measure.read_bytes(), None, ""))
        on.use()
        run = core.Kept.capture(
            on.schema.layout, profile, _text(budget), record_passes, modules, None, skips=record_skips
        )
        _write(Path(path), run)
        return _report(run.output(False)[1])
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None


def replay(path: Path | str) -> dict[str, Any]:
    """Judge a saved run using its own map and compiled modules.

    Give a path to a kept file. Return the fresh report, including any
    refusal. An unreadable or incompatible run raises SchemaError.
    Use `lox replay` to compare the answers with the saved report.
    """
    return _report(_again(open_run(Path(path)))[2])


def command(path: Path, jobs: str = "1", result: dict[str, Any] | None = None) -> int:
    """Compare the full answers, even when no rule reported a finding."""
    same, line, _ = _again(open_run(path), jobs)
    if result is None:
        print(line)
    else:
        result.update(same=same, comparison=line)
    return 0 if same else 1


def inspect(args: argparse.Namespace) -> int:
    """Use only the saved inputs, never build or import from an archive."""
    from loxodrome.rules import explain, report

    if args.map or args.profile or getattr(args, "rule", None) or (args.report and args.use != Path(".")):
        raise SchemaError("Give the kept run alone. It already contains the rules, map and profile.")
    path = args.report or args.use
    out = args.out if args.command == "report" else args.html
    if out and out.resolve() == path.resolve():
        raise SchemaError("Choose an output file separate from the kept run.")
    kept = open_run(path)
    try:
        if args.command == "explain":
            return explain.kept(args, path, kept)
        same, line, fresh = _again(kept)
        if not same:
            raise SchemaError(line)
        return report.kept(args, path, kept, json.loads(fresh))
    except (ValueError, KeyError, TypeError, IndexError, RecursionError) as wrong:
        raise SchemaError(f"Could not inspect the kept run. {wrong}") from None


def open_run(path: Path) -> core.Kept:
    """Bound both compressed and expanded bytes and reject extra streams or trailing data."""
    try:
        with path.open("rb") as stream:
            header = stream.readline(65537)
            if header == b"LOXROW1\n":
                raise SchemaError("This is a packed map. Give replay the run saved by lox judge --packed --keep.")
            if not header.endswith(b"\n"):
                raise SchemaError("Invalid kept run manifest.")
            line = header[:-1].decode("utf-8")
            length = core.kept_length(line)
            limit = length + length // 100 + 1024
            packed = stream.read(limit + 1)
            if len(packed) > limit:
                raise SchemaError("The compressed run is too large.")
        decoder = zlib.decompressobj()
        body = decoder.decompress(packed, length + 1)
        if len(body) != length or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise SchemaError("The compressed run is incomplete or has extra data.")
        return core.Kept(line, body)
    except zlib.error:
        raise SchemaError("Cannot decompress the kept run.") from None
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None


def from_files(
    args: argparse.Namespace,
    layout: Path,
    rows: Path,
    modules: list[Path],
    budgets: Path,
    sources: dict[str, str],
    rules: list[Path],
) -> int:
    """Judge and save the very same bytes, including any settings beside compiled rules."""
    separate(args.keep, budgets.parent, rules + modules, [layout, rows, budgets, args.profile])
    try:
        builds = [
            (str(path), path.read_bytes(), sources.get(str(path)), _text(path.with_suffix(".toml"))) for path in modules
        ]
        run = core.Kept.capture(
            _text(layout),
            _text(args.profile),
            _text(budgets),
            args.record_passes,
            builds,
            rows if args.packed else rows.read_bytes().decode(),
            jobs=args.jobs,
            skips=args.record_skips,
        )
        _write(args.keep, run)
        status, output = run.output(
            not args.json and (args.force_text or not (args.record_passes or args.record_skips))
        )
        if args.structured:
            args.result = json.loads(output)
            if run.unmeasured:
                args.result["unmeasured"] = run.unmeasured
        elif args.force_text and status == 3:
            print(f"{rows}: {json.loads(output)['problems'][0]['text']}", file=sys.stderr)
        else:
            if args.force_text:
                for name in run.unmeasured:
                    print(f"{name}: No measurements on this map. Check subjects, switches and empty returns.")
            print(output, end="")
            if args.force_text and run.first_finding:
                print("Next: " + shlex.join(["lox", "explain", run.first_finding, str(args.keep)]))
        return status
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None


def separate(path: Path, folder: Path, rules: list[Path], inputs: list[Path | None], what: str = "kept run") -> None:
    """Refuse to write over anything that the command reads."""
    target = path.resolve()
    files = [folder / "schema.toml", *rules, *(p.with_suffix(".toml") for p in rules), *inputs]
    if any(target == p.resolve() for p in files if p):
        raise SchemaError(f"Choose a separate output file for the {what}.")


def _write(path: Path, run: core.Kept) -> None:
    line, body = run.pack()
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(line.encode() + b"\n")
            output.write(zlib.compress(body, 6))
            output.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _text(path: Path | None) -> str:
    return path.read_bytes().decode() if path and path.is_file() else ""


def _again(run: core.Kept, jobs: str = "1") -> tuple[bool, str, str]:
    try:
        return run.replay(jobs=jobs)
    except ValueError as wrong:
        raise SchemaError(str(wrong)) from None


def _report(text: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(text)
    for part in (data, data["tried"]):
        _source_ids(part["findings"])
        _source_ids(part["gaps"])
    return data
