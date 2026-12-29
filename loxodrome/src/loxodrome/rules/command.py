"""The command `lox`: build and judge rules on a map."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from loxodrome.rules import build, find, fuzz
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use, schema_at


def main() -> int:
    """Run one command."""
    parser = argparse.ArgumentParser(prog="lox", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, text: str) -> argparse.ArgumentParser:
        made = commands.add_parser(name, help=text, description=text)
        made.add_argument("use", type=Path, help="folder with schema.toml and rules/")
        return made

    upgrade = command("upgrade", "Show changes to old rule examples without importing code")
    upgrade.add_argument("--write", action="store_true", help="apply the displayed edits")
    one = command("check", "Check the schema, and every rule with its examples")
    one.add_argument("rule", nargs="*", help="only these rules")
    command("said", "Print what a rule says about itself, as JSON").add_argument("rule", help="its id or its file")
    command("describe", "Print the schema as a page to read")
    command("types", "Print TypeScript types for the rows")
    command("layout", "Print the schema as JSON")
    proposal = "Check old rules and data against a proposed schema"
    change = commands.add_parser("schema-change", help=proposal, description=proposal)
    change.add_argument("old", type=Path, metavar="OLD", help="folder with schema.toml and rules/, or just a schema")
    change.add_argument("new", type=Path, metavar="NEW", help="proposed schema file or its folder")
    change.add_argument("--json", action="store_true", help="print the full report as JSON")

    replay = commands.add_parser("replay", help="Judge a kept run again and compare the answers")
    replay.add_argument("file", type=Path, metavar="FILE")
    replay.add_argument("--jobs", default="1", metavar="N|auto", help="judge whole rules on N workers")
    replay.add_argument("--packed", action="store_true", help=argparse.SUPPRESS)
    replay.add_argument("--spill", type=Path, help=argparse.SUPPRESS)
    record = commands.add_parser("record", help="Record one decision from trusted source and a map")
    record.add_argument("key", metavar="KEY", help="complete comparison key, including partner and station")
    record.add_argument("rule", type=Path, metavar="RULE", help="source file under rules/ (.py, .rs or .ts)")
    record.add_argument("--out", type=Path, required=True, metavar="FILE", help="private decision recording")
    record.add_argument("--map", type=Path, metavar="FILE")
    record.add_argument("--profile", type=Path, metavar="FILE")
    record.add_argument("--make", action="store_true", help="rebuild custom measurements in a checkout")
    record.add_argument("--json", action="store_true", help="print recorded decisions")
    difference = commands.add_parser("difference", help="Show the first change that affected a recorded key")
    difference.add_argument("before", type=Path, metavar="BEFORE")
    difference.add_argument("after", type=Path, metavar="AFTER")
    difference.add_argument("--html", type=Path, metavar="FILE", help="write an offline comparison")
    difference.add_argument("--json", action="store_true", help="print all evidence as JSON")
    difference.add_argument("--maps", type=Path, metavar="DIR", help="write reduced before.json and after.json")
    build.arguments(commands)
    find.arguments(commands)
    fuzz.arguments(commands)
    # argparse would echo the value of an unrecognised option in its error.
    if sys.argv[1:2] == ["report"] and any(a.partition("=")[0] in ("--token", "--louvre-token") for a in sys.argv[2:]):
        parser.error("Use LOUVRE_TOKEN or LOUVRE_TOKEN_FILE for the Louvre token.")
    given = parser.parse_args()
    try:
        if given.command in ("record", "difference"):
            from loxodrome.rules.difference.cli import run as inspect_decision

            return inspect_decision(given)
        if given.command == "upgrade":
            from loxodrome.rules.upgrade import run as apply_edits

            return apply_edits(given.use, given.write)
        if given.command == "replay":
            from loxodrome.rules import keep

            if given.spill:
                raise SchemaError("Replay compares the whole report in memory. Omit --spill.")
            if given.packed:
                raise SchemaError("Replay uses the saved map. Use --packed with lox judge --keep, then replay the run.")
            return keep.command(given.file, given.jobs)
        if given.command in ("report", "explain") and (
            (given.use.is_file() and (given.use.parent.name != "rules" or given.use.suffix == ".lox"))
            or (given.report and given.report.suffix == ".lox")
        ):
            from loxodrome.rules.keep import inspect

            return inspect(given)
        if given.command == "watch":
            from loxodrome.rules import watch

            return watch.run(given)
        if given.command == "explain":
            from loxodrome.rules import explain

            return explain.run(given)
        if given.command == "schema-change":
            from loxodrome.rules.schema_change import run

            return run(given.old, given.new, given.json)
        if given.command == "find":
            return find.run(given)
        if given.command == "fuzz":
            return fuzz.run(given)
        if given.command in ("try", "judge", "report", "profile", "compile"):
            return build.run(given)
        return int(globals()[f"_{given.command}"](given))
    except BrokenPipeError:  # Who reads the output has seen enough, such as `head`.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except subprocess.CalledProcessError as failed:
        return failed.returncode
    except (SchemaError, OSError) as wrong:
        print(f"lox: {wrong}", file=sys.stderr)
        return 2


def _check(given: argparse.Namespace) -> int:
    from loxodrome.rules.check import check

    errors: dict[Path, str] = {}
    use = Use(given.use) if given.rule else Use.collect(given.use, errors)
    rules = [use.rule(id) for id in given.rule] if given.rule else use.rules
    schema = use.schema
    print(f"schema {schema.name} {schema.version}: {len(schema.kinds)} kinds, {len(schema.properties)} properties")
    for file, why in errors.items():
        print(f"FAILS {file}: {why}")
    failed = len(errors)
    for rule in rules:
        if not isinstance(rule.examples, (list, tuple)):
            print(f"FAILS {rule.file}: give a list of examples in EXAMPLES")
            failed += 1
            continue
        wrong = check(use.schema, rule)
        failed += bool(wrong)
        print(f"{'FAILS' if wrong else 'ok   '} {rule.rule.id}: {len(rule.examples)} examples")
        for text in wrong:
            print(f"      {text}")
    return 1 if failed else 0


def _said(given: argparse.Namespace) -> int:
    use = Use(given.use, Path(given.rule) if given.rule.endswith(".py") else None)
    rule = use.rule(given.rule)
    print(rule.said(use.schema))
    return 0


def _describe(given: argparse.Namespace) -> int:
    from loxodrome.rules.describe import markdown

    print(markdown(schema_at(given.use)), end="")
    return 0


def _types(given: argparse.Namespace) -> int:
    from loxodrome.rules.describe import typescript

    print(typescript(schema_at(given.use)), end="")
    return 0


def _layout(given: argparse.Namespace) -> int:
    from loxodrome.rules.load import printed

    print(printed("layout", given.use / "schema.toml"), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
