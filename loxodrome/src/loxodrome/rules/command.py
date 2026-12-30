"""The command `lox`: build and judge rules on a map."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from typing import NoReturn

from loxodrome import output
from loxodrome.completion import SHELLS, project, script
from loxodrome.console import COMMANDS, help_for
from loxodrome.console import main as main
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use, schema_at


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise SchemaError(message)


def run(argv: list[str], mode: str, reason: str) -> int:
    """Route help, usage errors, diagnostics and results through one boundary."""
    name = argv[0]
    original = Path.cwd()
    issues: list[output.Record] = []
    try:
        parsers = _parsers(name)
        if name not in parsers:
            if name.startswith("-"):
                raise SchemaError(_unknown("option", name, ["--text", "--help", "--json", "--version"]))
            raise SchemaError(_unknown("command", name, list(COMMANDS)))
        parser = parsers[name]
        if name == "report" and any(a.partition("=")[0] in ("--token", "--louvre-token") for a in argv):
            raise SchemaError("Use LOUVRE_TOKEN or LOUVRE_TOKEN_FILE for the Louvre token.")
        for arg in argv[1:]:
            if arg == "--":
                break
            if arg in ("-h", "--help"):
                return help_for(name, mode, reason, parser.format_help().rstrip())
            option = arg.partition("=")[0]
            if (
                option.startswith("--")
                and option not in parser._option_string_actions
                and not (parser.allow_abbrev and any(k.startswith(option) for k in parser._option_string_actions))
            ):
                raise SchemaError(_unknown("option", option, list(parser._option_string_actions)))
        given = parser.parse_args(argv[1:])
        given.command = name
        given.json = mode == "json"
        given.result = {}
        given.issues = issues
        given.force_text = reason in ("--text", "LOX_OUTPUT=text", "terminal")
        if name == "completion":
            given.script = script(given.shell, parsers)
        if hasattr(given, "offset"):
            if given.offset < 0 or (given.limit is not None and given.limit < 1):
                raise SchemaError("Use a positive --limit and a nonnegative --offset.")
            if given.full or given.offset or given.limit is not None:
                if given.force_text:
                    raise SchemaError("Use --json for paging.")
                given.json = True
                mode = "json"
                if not given.full and given.limit is None:
                    given.limit = 10
            elif mode == "json" and reason not in ("--json", "LOX_OUTPUT=json") and not getattr(given, "spill", None):
                given.limit = 10
            if given.limit and getattr(given, "spill", None):
                raise SchemaError("Use --full with --spill to stream all results.")
        given.caller = original
        _paths(given)
        if not given.json or name == "watch":
            return _dispatch(given)
        with output.machine(given):
            given.status = _dispatch(given)
        output.finish(given)
        return int(given.status)
    except (SchemaError, OSError, ValueError, subprocess.CalledProcessError, KeyboardInterrupt) as wrong:
        if isinstance(wrong, BrokenPipeError):
            raise
        status = 130 if isinstance(wrong, KeyboardInterrupt) else 2
        message = str(wrong) or "Interrupted."
        action = f"lox {name} --help" if name in COMMANDS else "lox --help"
        if "has no schema.toml" in message:
            action = "Run lox init in an empty folder or give the project folder."
        punctuation = "" if message.endswith((".", "?", "!")) else "."
        print(f"lox: {message}{punctuation} {action}", file=sys.stderr)
        if mode == "json":
            issues.append(output.problem(message, action, getattr(wrong, "filename", None)))
            output.emit(name, status, {}, issues=issues)
        return status
    finally:
        os.chdir(original)


def _unknown(what: str, word: str, choices: list[str]) -> str:
    from difflib import get_close_matches

    near = get_close_matches(word, choices, n=1, cutoff=0.35)
    return f"Unknown {what} {word}" + (f". Did you mean {near[0]}?" if near else "")


def _paths(args: argparse.Namespace) -> None:
    """Keep explicit operands relative to the caller while building from the import root."""
    here = Path.cwd()
    root = project(here)
    if args.command in ("init", "completion", "replay") or not (root / "schema.toml").is_file():
        return
    if args.command in ("report", "explain") and (args.use.is_file() or (args.report and args.report.suffix == ".lox")):
        return
    base = root
    # A dotted import like example.playground.kinds starts above the schema.
    for file in (root / "rules").glob("*.py"):
        if not file.is_file():
            continue
        with file.open("rb") as source:
            found = re.search(rb"^from ([\w.]+)\.kinds import ", source.read(8192), re.M)
        if found:
            package = Path(*found[1].decode().split("."))
            if root.parts[-len(package.parts) :] == package.parts:
                base = root.parents[len(package.parts) - 1]
                break
    if base == here:
        return

    def path(value: Path, folder: bool = False) -> Path:
        resolved = Path(os.path.abspath(value))
        if folder and resolved == here:
            resolved = root
        elif not value.exists() and not value.is_absolute() and (root / value).exists():
            resolved = (root / value).resolve()
        return Path(os.path.relpath(resolved, base))

    for key, value in vars(args).items():
        if isinstance(value, Path):
            if key in ("keep", "html", "out", "spill"):
                setattr(args, key, Path(os.path.relpath(value, base)))
            else:
                setattr(args, key, path(value, key in ("folder", "use", "source", "rule", "old", "new")))
    if args.command == "profile" and args.against and args.against != "clean":
        args.against = str(path(Path(args.against)))
    if args.command in ("check", "said"):

        def one(name: str) -> str:
            return str(path(Path(name))) if name.endswith(".py") else name

        args.rule = one(args.rule) if isinstance(args.rule, str) else [one(x) for x in args.rule]
    os.chdir(base)


def _parsers(selected: str) -> dict[str, argparse.ArgumentParser]:
    parser_type: type[argparse.ArgumentParser] = _Parser
    commands = argparse.ArgumentParser(prog="lox").add_subparsers(dest="command", parser_class=parser_type)
    init = commands.add_parser("init")
    init.add_argument("folder", nargs="?", type=Path, default=Path("."), help="empty or new directory")
    completion = commands.add_parser("completion")
    completion.add_argument("shell", choices=list(SHELLS))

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
    # Leave the compiler, finder and fuzzing imports out of check.
    if selected not in commands.choices or selected == "completion":
        from loxodrome.rules import build, find, fuzz

        build.arguments(commands)
        find.arguments(commands)
        fuzz.arguments(commands)
    codes = {
        "judge": "3 refused map, 1 stopped, 4 findings",
        "report": "5 failed publish, 3 refused map, 1 stopped, 4 findings",
        "watch": "3 refused map, 1 stopped",
        "explain": "3 refused map, 1 stopped",
        "replay": "1 changed answers",
        "check": "1 failed check",
        "try": "1 failed check",
        "compile": "1 failed build",
        "schema-change": "1 required changes",
        "fuzz": "1 failed check",
        "profile": "1 failed rule",
    }
    for name, parser in commands.choices.items():
        summary, first, second, after = COMMANDS[name]
        parser.description = summary
        parser.formatter_class = argparse.RawDescriptionHelpFormatter
        if "--json" not in parser._option_string_actions:
            parser.add_argument("--json", action="store_true", help="structured result")
        parser.add_argument("--text", action="store_true", help="human output")
        parser._option_string_actions["--json"].help = "complete JSON unless paged"
        if name in ("check", "find", "try", "judge", "fuzz", "schema-change", "explain"):
            group = parser.add_mutually_exclusive_group()
            group.add_argument("--limit", type=int, metavar="N", help="JSON items per list")
            group.add_argument("--full", action="store_true", help="all JSON items")
            parser.add_argument("--offset", type=int, default=0, metavar="N", help="skip N items per list")
        examples = "Examples after lox init" if name not in ("completion", "init") else "Examples"
        if name == "replay":
            examples = "After lox judge . --map map.json --keep run.lox"
        prefix = ""
        if name == "completion":
            prefix = (
                "Load now in bash or zsh (after compinit): source <(lox completion bash --text)\n"
                "Use zsh in place of bash, or lox completion fish --text | source.\n"
            )
        if name == "find":
            prefix = "Also try judge:Bin or direct:Bin.level.\n"
        if name == "explain":
            prefix = "Use a full finding key, including escapes. Builds in a private directory.\n"
        if name in ("judge", "report"):
            prefix = "Trials do not set the exit code. Check gaps and missing tables even on 0.\n"
        extras = ", " + codes[name] if name in codes else ""
        parser.epilog = (
            f"{prefix}{examples}\n  lox {first}\n  lox {second}\n"
            f"Exit 0 success, 2 usage/setup{extras}, 130 interrupted\nNext  lox {after}"
        )
    return dict(commands.choices)


def _dispatch(given: argparse.Namespace) -> int:
    if given.command == "init":
        from loxodrome.starter import create

        files = create(given.folder)
        given.next_step = "lox check ."
        if given.folder != Path("."):
            given.next_step = f"cd {shlex.quote(str(given.folder))} && lox check ."
        given.result = {"files": files}
        if not given.json:
            print("Created " + ", ".join(files))
            print(f"Next: {given.next_step}")
            print("Then try lox find . Bin.level and lox judge . --map map.json")
            print("Trace B with lox explain bin.fill/B --map map.json")
        return 0
    if given.command == "completion":
        given.result = {"shell": given.shell, "script": given.script}
        if not given.json:
            print(given.script, end="")
        return 0
    if given.command == "upgrade":
        from loxodrome.rules.upgrade import run as apply_edits

        if not given.json:
            return apply_edits(given.use, given.write)
        with redirect_stdout(StringIO()) as diff:
            status = apply_edits(given.use, given.write)
        given.result = dict(diff=diff.getvalue(), write=given.write)
        return status
    if given.command == "replay":
        from loxodrome.rules import keep

        if given.spill:
            raise SchemaError("Replay compares the whole report in memory. Omit --spill.")
        if given.packed:
            raise SchemaError("Replay uses the saved map. Use --packed with lox judge --keep, then replay the run.")
        if not given.json:
            return keep.command(given.file, given.jobs)
        with redirect_stdout(StringIO()) as line:
            status = keep.command(given.file, given.jobs)
        given.result = dict(same=status == 0, comparison=line.getvalue().strip())
        return status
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

        if not given.json:
            return run(given.old, given.new, False)
        with redirect_stdout(StringIO()) as buf:
            status = run(given.old, given.new, True)
        given.result = json.loads(buf.getvalue())
        return status
    if given.command == "find":
        from loxodrome.rules import find

        return find.run(given)
    if given.command == "fuzz":
        from loxodrome.rules import fuzz

        return fuzz.run(given)
    if given.command in ("try", "judge", "report", "profile", "compile"):
        from loxodrome.rules import build

        return build.run(given)
    direct = {"check": _check, "said": _said, "layout": _layout, "describe": _describe, "types": _types}
    return direct[given.command](given)


def _check(given: argparse.Namespace) -> int:
    from loxodrome.rules.check import check

    errors: dict[Path, str] = {}
    with redirect_stdout(sys.stderr):
        use = Use(given.use) if given.rule else Use.collect(given.use, errors)
    rules = [use.rule(id) for id in given.rule] if given.rule else use.rules
    schema = use.schema
    given.result = dict(
        schema=dict(
            name=schema.name, version=schema.version, kinds=len(schema.kinds), properties=len(schema.properties)
        ),
        rules=[],
    )
    if not given.json:
        print(
            f"schema {schema.name} {schema.version}: {len(schema.kinds)} kinds, {len(schema.properties)} properties",
            flush=True,
        )
    for file, why in errors.items():
        given.issues.append(
            output.problem(why, "Fix the declaration and run lox check .", str(file), use.ids.get(file))
        )
        if not given.json:
            print(f"FAILS {file}: {why}")
    failed = len(errors)
    for rule in rules:
        if not isinstance(rule.examples, (list, tuple)):
            given.issues.append(
                output.problem("Invalid EXAMPLES", "Give a list of examples.", str(rule.file), rule.rule.id)
            )
            if not given.json:
                print(f"FAILS {rule.file}: give a list of examples in EXAMPLES")
            failed += 1
            continue
        wrong = check(use.schema, rule)
        given.result["rules"].append(
            dict(id=rule.rule.id, file=str(rule.file), examples=len(rule.examples), ok=not wrong)
        )
        given.issues.extend(output.example_problem(text, str(rule.file), rule.rule.id) for text in wrong)
        failed += bool(wrong)
        if given.json:
            continue
        print(f"{'FAILS' if wrong else 'ok   '} {rule.rule.id}: {len(rule.examples)} examples")
        for text in wrong:
            print(f"      {text}")
    return 1 if failed else 0


def _said(given: argparse.Namespace) -> int:
    with redirect_stdout(sys.stderr):
        use = Use(given.use, Path(given.rule) if given.rule.endswith(".py") else None)
    rule = use.rule(given.rule)
    text = rule.said(use.schema)
    if given.json:
        given.result = json.loads(text)
    elif given.force_text:
        print(f"{rule.rule.id} ({rule.file})  {rule.judge.__doc__ or ''}")
        print(rule.settings, end="")
    else:
        print(text)
    return 0


def _describe(given: argparse.Namespace) -> int:
    from loxodrome.rules.describe import markdown

    text = markdown(schema_at(given.use))
    if given.json:
        given.result = {"markdown": text}
    else:
        print(text, end="")
    return 0


def _types(given: argparse.Namespace) -> int:
    from loxodrome.rules.describe import typescript

    text = typescript(schema_at(given.use))
    if given.json:
        given.result = {"typescript": text}
    else:
        print(text, end="")
    return 0


def _layout(given: argparse.Namespace) -> int:
    from loxodrome.rules.load import printed

    if given.force_text:
        return _describe(given)
    text = printed("layout", given.use / "schema.toml")
    if given.json:
        given.result = json.loads(text)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
