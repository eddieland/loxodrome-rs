"""Add CLI metadata without changing the fields of a rule, layout or report."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import sys
from collections.abc import Generator
from contextlib import contextmanager, redirect_stdout
from functools import cache
from tempfile import NamedTemporaryFile, TemporaryFile
from typing import Any

from .console import COMMANDS

Record = dict[str, Any]


@cache
def version() -> str:
    """Use the installed distribution, independent of rule and schema versions."""
    import importlib.metadata

    return importlib.metadata.version("loxodrome")


def problem(
    message: str, action: str, file: str | None = None, rule: str | None = None, *, code: str | None = None
) -> Record:
    """Keep absent positions unknown."""
    match = re.search(r"([^\n:]+\.(?:py|rs|ts|toml|json)):(\d+)", message)
    line = int(match[2]) if match else None
    issue: Record = dict(
        message=message, file=file or (match[1] if match else None), line=line, rule=rule, action=action
    )
    if code is not None:
        issue["code"] = code
    return issue


def example_problem(text: str, file: str, rule: str, code: str) -> Record:
    """Locate a literal example by name without reevaluating its drawing."""
    issue = problem(text, "Check the expected measurement and rerun lox check .", file, rule, code=code)
    name, sep, _ = text.partition(":")
    if issue["line"]:
        issue["action"] = "Correct the reported line and rerun lox check ."
        return issue
    if not sep:
        issue["action"] = "Fix the diagnostic and rerun lox check ."
        return issue
    import ast
    from pathlib import Path

    try:
        tree = ast.parse(Path(file).read_bytes())
    except (OSError, ValueError, SyntaxError):
        return issue
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "Example":
            if call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value == name:
                issue["line"] = call.lineno
                break
    return issue


def emit(
    command: str,
    status: int,
    data: Record,
    *,
    issues: list[Record] | None = None,
    args: argparse.Namespace | None = None,
) -> None:
    """One object per command, or per save for watch."""
    print(json_line(command, status, data, issues or [], args), flush=True)


def json_line(
    command: str, status: int, data: Record, issues: list[Record], args: argparse.Namespace | None = None
) -> str:
    """Format the complete result before watch checks whether the inputs changed."""
    cli = _metadata(command, status, data, issues, args)
    return json.dumps({"cli": cli, **data}, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _path_option(option: str, file: os.PathLike[str]) -> list[str]:
    name = str(file)
    return [f"{option}={name}"] if name.startswith("-") else [option, name]


def _metadata(command: str, status: int, data: Record, issues: list[Record], args: argparse.Namespace | None) -> Record:
    next_step = "lox " + COMMANDS[command][-1] if command in COMMANDS else "lox help"
    if command == "lox":
        next_step = "lox init"
    if status == 2:
        next_step = f"lox help {command}" if command in COMMANDS else "lox help"
    if status == 1 and command in ("check", "try", "judge", "compile", "fuzz"):
        next_step = "lox check ."
    if args and status in (0, 4):
        if command == "judge":
            findings = data.get("findings") or data.get("gaps") or data.get("tried", {}).get("findings")
            if findings and args.keep:
                next_step = shlex.join(["lox", "explain", findings[0]["key"], str(args.keep)])
            elif findings and not args.packed:
                parts = ["lox", "explain", findings[0]["key"], str(args.use)]
                if args.map:
                    parts.extend(_path_option("--map", args.map))
                if args.profile:
                    parts.extend(_path_option("--profile", args.profile))
                next_step = shlex.join(parts)
            else:
                next_step = "lox help explain"
        if command == "init":
            next_step = args.next_step
        if command == "replay":
            next_step = shlex.join(["lox", "report", str(args.file)])
        if command == "report":
            next_step = "lox help explain"
        if command == "try" and not getattr(args, "map", None):
            next_step = "lox help judge"
    report = data.get("judge", data)
    if command == "try":
        for entry in data.get("rules", [data]):
            for text in entry.get("wrong", []):
                issues.append(problem(text, "Check the examples and limits.", rule=entry.get("rule", {}).get("id")))
    if command == "schema-change" and args and status == 1:
        for item in data["rules"]:
            if item["status"] == "BUILD AGAIN CANNOT HELP":
                for note in item["reasons"]:
                    path = args.old if note["schema"] == "OLD" else args.new
                    file = path / "schema.toml" if path.is_dir() else path
                    issue = problem(note["reason"], "Update the rule or amend the proposal.", str(file), item["id"])
                    issue["line"] = note["line"]
                    issues.append(issue)
        for change in data["data"]:
            if change["action"] in ("give", "refuse"):
                issue = problem(change["reason"], "Adapt the data before switching schemas.")
                issue["line"] = change["line"]
                issues.append(issue)
    if command == "fuzz":
        for entry in data.get("rules", []):
            reason = entry.get("error") or entry.get("incomplete")
            if reason or entry.get("failure"):
                issues.append(
                    problem(
                        str(reason or "Counterexample found."),
                        entry.get("action", "Replay this seed and check the example."),
                        entry.get("file"),
                        entry.get("rule"),
                    )
                )
    if command == "explain" and status and data.get("why"):
        issues.append(problem(data["why"], "Check the input and rule.", rule=data.get("rule")))
    for item in report.get("problems", []):
        if isinstance(item, dict):
            issues.append(
                problem(
                    str(item.get("text", item)),
                    "Correct the map and judge again.",
                    str(args.map) if args and getattr(args, "map", None) else None,
                    code=item.get("code"),
                )
            )
    for stop in report.get("stopped", []):
        if isinstance(stop, dict):
            issues.append(
                problem(
                    stop["why"],
                    "Repair the rule and run lox try .",
                    stop.get("file"),
                    stop.get("rule"),
                    code=stop.get("code"),
                )
            )
    if status and status != 4 and not issues:
        code = None
        if command == "check":
            from .rules import core

            code = core.diagnostic("Internal")
        issues.append(
            problem(
                {
                    1: "Check failed.",
                    2: "Setup failed.",
                    3: "Map refused.",
                    5: "Publishing failed.",
                    130: "Interrupted.",
                }.get(status, "Command failed."),
                next_step,
                code=code,
            )
        )
    cli: Record = dict(command=command, version=version(), ok=status == 0, exit=status, problems=issues, next=next_step)
    if status == 4:
        cli["status"] = "findings"
    if args and getattr(args, "limit", None) is not None:
        _page(cli, data, args)
    return cli


def _page(cli: Record, data: Record, args: argparse.Namespace) -> None:
    start, limit = args.offset, args.limit
    totals = {}
    for prefix, obj in [("", data), ("tried.", data.get("tried", {}))]:
        for name in (
            "findings",
            "passed",
            "pass_readings",
            "skipped",
            "gaps",
            "rules",
            "measurements",
            "unused",
            "builds",
            "stopped",
            "notes",
            "unmeasured",
            "data",
            "occurrences",
        ):
            value = obj.get(name)
            if isinstance(value, (list, dict)):
                totals[prefix + name] = len(value)
                obj[name] = (
                    dict(list(value.items())[start : start + limit])
                    if isinstance(value, dict)
                    else value[start : start + limit]
                )
    page: Record = dict(offset=start, limit=limit, totals=totals)
    if args.command == "find" and data.get("rules"):
        for hit in data["rules"]:
            hit.pop("uses", None)
        page["omitted"] = ["rules[].uses"]
    if args.command == "try":
        entries = data.get("rules", [data])
        for index, entry in enumerate(entries):
            rows = entry.get("map", {})
            if rows and "fail" in rows:
                key = entry["rule"]["id"] + ".map.fail"
                totals[key] = len(rows["fail"])
                # Folder pages advance through rules. Open a single rule for its later failures.
                if "rules" in data and totals[key] > limit:
                    file = str(args.rule_files[start + index])
                    cmd = ["lox", "--json", "try", file, "--limit", str(limit), "--offset", str(limit)]
                    if args.map:
                        cmd += _path_option("--map", args.map)
                    page.setdefault("failures", {})[key] = shlex.join(cmd)
                offset = 0 if "rules" in data else start
                rows["fail"] = rows["fail"][offset : offset + limit]
    problems = cli["problems"]
    totals["cli.problems"] = len(problems)
    cli["problems"] = problems[start : start + limit]
    if any(n > start + limit for key, n in totals.items() if "rules" not in data or not key.endswith(".map.fail")):
        page["more"] = f"--limit {limit} --offset {start + limit}"
    elif "failures" in page:
        page["more"] = "--full"
    if start or "omitted" in page or any(n > limit for n in totals.values()):
        page["full"] = "--json --full"
        cli["page"] = page


@contextmanager
def redirected(fd: int, to: int) -> Generator[int]:
    """Native commands and children write descriptors, not Python streams."""
    sys.stdout.flush()
    sys.stderr.flush()
    saved = os.dup(fd)
    try:
        os.dup2(to, fd)
        yield saved
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os.dup2(saved, fd)
            os.close(saved)


@contextmanager
def machine(args: argparse.Namespace) -> Generator[None]:
    """Reserve stdout for the final result, even when imported code prints."""
    with TemporaryFile() as errors:
        try:
            with redirected(2, errors.fileno()), redirected(1, 2), redirect_stdout(sys.stderr):
                yield
        finally:
            errors.seek(0)
            message = errors.read(8192).decode(errors="replace")
            errors.seek(0)
            shutil.copyfileobj(errors, sys.stderr.buffer)
            if (
                message
                and not args.issues
                and getattr(args, "status", 2) in (1, 2, 5)
                and not args.result.get("stopped")
            ):
                lines = [
                    s for s in message.splitlines() if not s.startswith(("Ruff may rewrite", "Building ", "note: "))
                ]
                if lines:
                    code = None
                    if args.command == "check":
                        from .rules import core

                        code = core.diagnostic("Tool")
                    for line in lines:
                        issue = problem(line.removeprefix("lox-compile: "), "Fix the diagnostic and retry.", code=code)
                        if issue["file"]:
                            args.issues.append(issue)
                            break
                    else:
                        if hasattr(args, "status") and not args.result:
                            args.issues.append(problem(lines[0], "Fix the diagnostic and retry.", code=code))


@contextmanager
def native(args: argparse.Namespace) -> Generator[None]:
    """Read a native command's JSON, keeping spill reports on disk."""
    if not args.structured:
        yield
        return
    with NamedTemporaryFile() as result:
        with redirected(1, result.fileno()):
            yield
        if not result.seek(0, os.SEEK_END):
            return
        result.seek(0)
        if getattr(args, "spill", None):
            from .rules import core

            # Check the entire document before publishing a single byte.
            if result.read(1) != b"{":
                raise ValueError("Expected a JSON report from judge.")
            args.result = json.loads(core.spill_summary(result.name))
            args.spilled = os.fdopen(os.dup(result.fileno()), "rb")
        else:
            args.result = json.load(result)


def finish(args: argparse.Namespace) -> None:
    """Write the result after restoring stdout."""
    if getattr(args, "spilled", None) is not None:
        with args.spilled as stream:
            cli = _metadata(args.command, args.status, args.result, args.issues, args)
            print('{"cli":' + json.dumps(cli, allow_nan=False, separators=(",", ":")) + ",", end="", flush=True)
            stream.seek(1)
            shutil.copyfileobj(stream, sys.stdout.buffer)
    else:
        emit(args.command, args.status, args.result, issues=args.issues, args=args)
