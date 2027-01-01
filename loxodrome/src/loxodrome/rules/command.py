"""The command `lox`: build and judge rules on a map."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from collections.abc import Sequence
from contextlib import chdir
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, override

from loxodrome import output
from loxodrome.completion import SHELLS, script
from loxodrome.console import COMMANDS, help_for
from loxodrome.console import main as main
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.files import Files
from loxodrome.rules.load import Use, schema_at

if TYPE_CHECKING:
    from loxodrome.rules.unwritten import Unwritten


class _ShowHelp(Exception):
    """Let argparse resolve help, including unambiguous abbreviations."""


class _Ordered(argparse.ArgumentParser):
    """Take the words after an option as current Python does.

    Python 3.12.3 gives an optional word up as empty at the first option. It
    then refuses `find . --words crosses itself` and `explain KEY --map M FOLDER`.
    """

    @override
    def _match_arguments_partial(self, actions: Sequence[argparse.Action], arg_strings_pattern: str) -> list[int]:
        counts = super()._match_arguments_partial(actions, arg_strings_pattern)
        # O is an option. What matched nothing before it can still match after it.
        if arg_strings_pattern[sum(counts) :].startswith("O"):
            while counts and not counts[-1]:
                counts.pop()
        return counts


class _Parser(_Ordered):
    @override
    def print_help(self, file: object = None) -> NoReturn:
        raise _ShowHelp

    @override
    def error(self, message: str) -> NoReturn:
        raise SchemaError(message)


def run(argv: list[str], mode: str, reason: str) -> int:
    """Route help, usage errors, diagnostics and results through one boundary."""
    guide = argv[:1] == ["help"]
    if guide:
        argv = argv[1:]
    name = argv[0] if argv else "lox"
    if name in ("--h", "--he", "--hel"):
        name = "--help"
    issues: list[output.Record] = []
    try:
        # Preserve argparse's exact usage, error streams and status for existing scripts.
        legacy = mode == "legacy" and not guide and name not in ("init", "completion") and not sys.stdout.isatty()
        root, parsers = _parsers(name, legacy)
        if name == "report" and any(a.partition("=")[0] in ("--token", "--louvre-token") for a in argv):
            message = "Use LOUVRE_TOKEN or LOUVRE_TOKEN_FILE for the Louvre token."
            if legacy:
                root.error(message)
            raise SchemaError(message)
        if legacy:
            given = root.parse_args(argv)
        else:
            if name in ("--help", "-h"):
                if mode == "json":
                    return help_for("lox", mode, reason, root.format_help().rstrip())
                root.print_help()
                return 0
            if name not in parsers:
                if name.startswith("-"):
                    raise SchemaError(_unknown("option", name, ["--help", "--version", "--text", "--json"]))
                raise SchemaError(_unknown("command", name, list(COMMANDS)))
            parser = parsers[name]
            extended = guide or name in ("init", "completion", "said", "check", "profile") or mode != "legacy"
            if extended:
                for key, one in parsers.items():
                    _options(key, one)
                _guide(name, parser)
            if guide:
                return help_for(name, mode, reason, parser.format_help().rstrip())
            for arg in argv[1:]:
                if arg == "--":
                    break
                option = arg.partition("=")[0]
                if option.startswith("--") and option not in parser._option_string_actions:
                    if not parser.allow_abbrev or not any(k.startswith(option) for k in parser._option_string_actions):
                        raise SchemaError(_unknown("option", option, list(parser._option_string_actions)))
            try:
                given = parser.parse_args(argv[1:])
            except _ShowHelp:
                if extended:
                    return help_for(name, mode, reason, parser.format_help().rstrip())
                print(parser.format_help(), end="")
                return 0
        given.command = name
        given.structured = mode == "json"
        given.json = given.structured or getattr(given, "json", False)
        given.force_text = mode == "text"
        given.result = {}
        given.issues = issues
        if name == "completion":
            given.script = script(given.shell, parsers)
        if hasattr(given, "offset"):
            if given.offset < 0 or (given.limit is not None and given.limit < 1):
                raise SchemaError("Use a positive --limit and a nonnegative --offset.")
            if given.full and given.offset:
                raise SchemaError("Omit --offset to request the full result.")
            if given.full or given.offset or given.limit is not None:
                if given.force_text:
                    raise SchemaError("Use --json for paging.")
                if not given.full and given.limit is None:
                    given.limit = 10
            elif given.structured and reason not in ("--json", "LOX_OUTPUT=json") and not getattr(given, "spill", None):
                given.limit = 10
            if given.limit and getattr(given, "spill", None):
                raise SchemaError("Use --full with --spill to stream all results.")
        if not given.structured or name == "watch":
            return _dispatch(given)
        with output.machine(given):
            given.status = _dispatch(given)
        output.finish(given)
        return int(given.status)
    except BrokenPipeError:
        raise
    except (SchemaError, OSError, ValueError, subprocess.CalledProcessError, KeyboardInterrupt) as wrong:
        status = 130 if isinstance(wrong, KeyboardInterrupt) else 2
        if isinstance(wrong, subprocess.CalledProcessError):
            status = wrong.returncode
            if mode == "legacy":
                return status
        message = str(wrong) or "Interrupted."
        action = f"lox help {name}" if name in COMMANDS else "lox help"
        if "has no schema.toml" in message:
            action = "Run lox init in an empty folder or give the project folder."
        print(f"lox: {message}", file=sys.stderr)
        if mode == "json":
            issues.append(output.problem(message, action, getattr(wrong, "filename", None)))
            output.emit(name, status, {}, issues=issues)
        return status


def _unknown(what: str, word: str, choices: list[str]) -> str:
    from difflib import get_close_matches

    near = get_close_matches(word, choices, n=1, cutoff=0.35)
    return f"Unknown {what} {word}" + (f". Did you mean {near[0]}?" if near else "")


def _parsers(selected: str, legacy: bool) -> tuple[argparse.ArgumentParser, dict[str, argparse.ArgumentParser]]:
    root = argparse.ArgumentParser(prog="lox", description=__doc__)
    root.epilog = "Start in an empty folder with lox init, then lox check . For examples, run lox help COMMAND."
    parser_type: type[argparse.ArgumentParser] = _Ordered if legacy else _Parser
    commands = root.add_subparsers(dest="command", required=True, parser_class=parser_type)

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
    command("json-schema", COMMANDS["json-schema"][0])
    proposal = "Check old rules and data against a proposed schema"
    change = commands.add_parser("schema-change", help=proposal, description=proposal)
    change.add_argument("old", type=Path, metavar="OLD", help="folder with schema.toml and rules/, or just a schema")
    change.add_argument("new", type=Path, metavar="NEW", help="proposed schema file or its folder")
    change.add_argument("--json", action="store_true", help="print the full report as JSON")

    from loxodrome.rules.shadow.display import PROMISE, WORDS

    shadow = commands.add_parser(
        "shadow",
        help=COMMANDS["shadow"][0],
        description=COMMANDS["shadow"][0],
        epilog=f"{PROMISE}\nEach line is a change, a key, then the active and the candidate side.\n{WORDS}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    shadow.add_argument("active", type=Path, metavar="ACTIVE", help="folder whose judgement sets the exit code")
    shadow.add_argument("candidate", type=Path, metavar="CANDIDATE", help="folder to try alongside it")
    shadow.add_argument("--map", required=True, type=Path, metavar="MAP", help="one JSON map for both folders")
    shadow.add_argument("--html", type=Path, metavar="FILE", help="write an offline comparison page")
    shadow.add_argument("--json", action="store_true", help="include both reports and the comparison")
    shadow.add_argument("--text", action="store_true", help="print the comparison by key")
    replay = commands.add_parser("replay", help="Judge a kept run again and compare the answers")
    replay.add_argument("file", type=Path, metavar="FILE")
    replay.add_argument("--jobs", default="1", metavar="N|auto", help="judge whole rules on N workers")
    replay.add_argument("--packed", action="store_true", help=argparse.SUPPRESS)
    replay.add_argument("--spill", type=Path, help=argparse.SUPPRESS)
    # Leave the compiler, finder and fuzzing imports out of check.
    if legacy or selected not in commands.choices:
        from loxodrome.rules import build, find, fuzz

        build.arguments(commands)
        find.arguments(commands)
        fuzz.arguments(commands)
    if not legacy and selected not in ("--help", "-h"):
        init = commands.add_parser("init")
        init.add_argument("folder", nargs="?", type=Path, default=Path("."), help="empty or new directory")
        completion = commands.add_parser("completion")
        completion.add_argument("shell", choices=list(SHELLS))
    return root, dict(commands.choices)


def _options(name: str, parser: argparse.ArgumentParser) -> None:
    if "--json" not in parser._option_string_actions:
        parser.add_argument("--json", action="store_true", help="structured result")
    if "--text" not in parser._option_string_actions:
        parser.add_argument("--text", action="store_true", help="human output")
    if name in ("check", "find", "try", "judge", "fuzz", "schema-change", "explain"):
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--limit", type=int, metavar="N", help="JSON items per list")
        group.add_argument("--full", action="store_true", help="all JSON items")
        parser.add_argument("--offset", type=int, default=0, metavar="N", help="skip N items per list")


def _guide(name: str, parser: argparse.ArgumentParser) -> None:
    codes = {
        "shadow": "3 active map refusal, 1 active stop, 4 active findings",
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
    summary, first, second, after = COMMANDS[name]
    parser.description = summary + "\nFor the CLI envelope, put --json before the command."
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    examples = "Examples after lox init" if name not in ("completion", "init") else "Examples"
    if name == "replay":
        examples = "After lox judge . --map map.json --keep run.lox"
    prefix = ""
    if name in ("check", "said", "init"):
        prefix = "Put literal Python settings on @rule or in a sibling TOML file. Choose one.\n"
    if name == "profile":
        prefix = (
            "JSON lists repeated questions in again (one judgement) and across (later judgements).\n"
            "Check repeats_lower_bound and repeat_sites_limited before relying on counts and lines.\n"
            "EXPERIMENTAL: give a folder to see what its rules ask twice on one map, and how much time\n"
            "sharing, batching or fewer modules could save. It has the names of your rules.\n"
            "--share FILE writes a new file without names for somebody else. It sends nothing.\n"
            "--key FILE beside it writes, for you alone, which rule has which number there.\n"
        )
    if name == "completion":
        prefix = (
            "Load now in bash or zsh (after compinit): source <(lox completion bash --text)\n"
            "Use zsh in place of bash, or lox completion fish --text | source.\n"
        )
    if name == "shadow":
        examples = "Examples with two trusted rule folders"
        prefix = f"{parser.epilog}\nOnly the active judgement sets the exit code.\n"
    if name == "watch":
        prefix = f"{parser.epilog}\nJSON writes one document per line for each save. Use --once for one answer.\n"
    if name == "find":
        prefix = "Also try judge:Bin or direct:Bin.level.\n"
    if name == "explain":
        prefix = "Use a full finding key, including escapes. Builds in a private directory.\n"
    if name == "json-schema":
        prefix = (
            "Only the loader checks repeated ids, link targets, extent, lines without\n"
            "two distinct places, and quantities after conversion.\n"
        )
    if name in ("judge", "report"):
        prefix = "Trials do not set the exit code. Check gaps and missing tables even on 0.\n"
    extras = ", " + codes[name] if name in codes else ""
    parser.epilog = (
        f"{prefix}{examples}\n  lox {first}\n  lox {second}\n"
        f"Exit 0 success, 2 usage/setup{extras}, 130 interrupted\nNext  lox {after}"
    )


def _dispatch(given: argparse.Namespace) -> int:
    if given.command == "init":
        from loxodrome.starter import create

        files = create(given.folder)
        given.next_step = "lox check ."
        if given.folder != Path("."):
            given.next_step = f"cd {shlex.quote(str(given.folder))} && lox check ."
        given.result = {"files": files}
        if not given.structured:
            print("Created " + ", ".join(files))
            print(f"Next: {given.next_step}")
            print("Then try lox find . Bin.level and lox judge . --map map.json --text")
            print("Trace B with lox explain bin.fill/B --map map.json")
        return 0
    if given.command == "completion":
        given.result = {"shell": given.shell, "script": given.script}
        if not given.structured:
            print(given.script, end="")
        return 0
    if given.command == "upgrade":
        from loxodrome.rules.upgrade import run as apply_edits

        return apply_edits(given.use, given.write, given.result if given.structured else None)
    if given.command == "shadow":
        from loxodrome.rules import shadow

        return shadow.run(given)
    if given.command == "replay":
        from loxodrome.rules import keep

        if given.spill:
            raise SchemaError("Replay compares the whole report in memory. Omit --spill.")
        if given.packed:
            raise SchemaError("Replay uses the saved map. Use --packed with lox judge --keep, then replay the run.")
        return keep.command(given.file, given.jobs, given.result if given.structured else None)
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

        return run(given.old, given.new, given.json, given.result if given.structured else None)
    if given.command == "find":
        from loxodrome.rules import find

        return find.run(given)
    if given.command == "fuzz":
        from loxodrome.rules import fuzz

        return fuzz.run(given)
    if given.command in ("try", "judge", "report", "profile", "compile"):
        from loxodrome.rules import build

        return build.run(given)
    direct = {
        "check": _check,
        "said": _said,
        "layout": _layout,
        "json-schema": _layout,
        "describe": _describe,
        "types": _types,
    }
    return direct[given.command](given)


def _check(given: argparse.Namespace) -> int:
    from loxodrome.rules.unwritten import unwritten

    with unwritten() as judge:
        return _checked(given, judge)


def _checked(given: argparse.Namespace, judge: Unwritten) -> int:
    from loxodrome.rules import build
    from loxodrome.rules.check import check

    folder = build._relative(given.use)
    names = [os.path.relpath(name) if name.endswith(".py") else name for name in given.rule]
    judged = judge.checked(folder, names)
    errors: dict[Path, str] = {}
    if names or judged.errors or not judged.rules:
        # Load what judge refuses too. Its own message can be the better advice.
        use = Use(folder) if names else Use.collect(folder, errors)
        rules, ids, schema = [use.rule(name) for name in names] or use.rules, use.ids, use.schema
    else:
        rules, ids, schema = list(judged.rules.values()), judged.ids, judged.schema

    def add_refusal(file: Path, wrong: list[str]) -> list[str]:
        """Only what passed the judge's own loader, type checker and compiler can be ok."""
        why = "" if file in judged.rules else judged.errors.get(file, "not checked, give its path")
        if why:
            after = " (after Ruff rewrites the file)" if file in judge.texts else ""
            wrong = [*(text for text in wrong if text != why), why + after]
        return [judge.named(text) for text in wrong]

    given.result = dict(
        schema=dict(
            name=schema.name, version=schema.version, kinds=len(schema.kinds), properties=len(schema.properties)
        ),
        rules=[],
    )
    if not given.structured:
        print(
            f"schema {schema.name} {schema.version}: {len(schema.kinds)} kinds, {len(schema.properties)} properties",
            flush=True,
        )
    if not rules and not errors and (foreign := Files(folder).rules(".rs", ".ts", empty=True)):
        message = "Checked no rules. This folder has Rust or TypeScript sources and no Python rules."
        action = f"In a checkout, run make try rule={shlex.quote(str(foreign[0]))}"
        given.issues.append(output.problem(message, action, str(foreign[0])))
        if not given.structured:
            print(f"{message} {action}")
        return 1
    for file, why in errors.items():
        why = "\n      ".join(add_refusal(file, [why]))
        given.issues.append(output.problem(why, "Fix the declaration and run lox check .", str(file), ids.get(file)))
        if not given.structured:
            print(f"FAILS {file}: {why}")
    failed = len(errors)
    for rule in rules:
        if not isinstance(rule.examples, (list, tuple)):
            given.issues.append(
                output.problem("Invalid EXAMPLES", "Give a list of examples.", str(rule.file), rule.rule.id)
            )
            if not given.structured:
                print(f"FAILS {rule.file}: give a list of examples in EXAMPLES")
            failed += 1
            continue
        wrong = add_refusal(rule.file, check(schema, rule))
        given.result["rules"].append(
            dict(id=rule.rule.id, file=str(rule.file), examples=len(rule.examples), ok=not wrong)
        )
        with chdir(judge.project):
            # Find an example's line in the author's text.
            given.issues.extend(output.example_problem(text, str(rule.file), rule.rule.id) for text in wrong)
        failed += bool(wrong)
        if given.structured:
            continue
        print(f"{'FAILS' if wrong else 'ok   '} {rule.rule.id}: {len(rule.examples)} examples")
        for text in wrong:
            print(f"      {text}")
    return 1 if failed else 0


def _said(given: argparse.Namespace) -> int:
    use = Use(given.use, Path(given.rule) if given.rule.endswith(".py") else None)
    rule = use.rule(given.rule)
    text = rule.said(use.schema)
    if given.structured:
        given.result = json.loads(text)
    elif given.force_text:
        print(f"{rule.rule.id} ({rule.file})  {rule.judge.__doc__ or ''}")
        print(rule.settings, end="")
    else:
        print(text)
    return 0


def _describe(given: argparse.Namespace) -> int:
    from loxodrome.rules.describe import markdown

    # `lox layout --text` gives this page too.
    text = markdown(schema_at(given.use), "lox layout --text" if given.command == "layout" else "lox describe")
    if given.structured:
        given.result = {"markdown": text}
    else:
        print(text, end="")
    return 0


def _types(given: argparse.Namespace) -> int:
    from loxodrome.rules.describe import typescript

    text = typescript(schema_at(given.use))
    if given.structured:
        given.result = {"typescript": text}
    else:
        print(text, end="")
    return 0


def _layout(given: argparse.Namespace) -> int:
    from loxodrome.rules.load import printed

    if given.command == "layout" and given.force_text:
        return _describe(given)
    text = printed(given.command, given.use / "schema.toml")
    if given.structured:
        given.result = json.loads(text)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
