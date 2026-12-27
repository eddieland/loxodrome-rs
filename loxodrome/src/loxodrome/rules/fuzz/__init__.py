"""Search small maps for a stopped rule or contradictory answers."""

from __future__ import annotations

import argparse
import json
import math
import os
import shlex
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from time import monotonic

from loxodrome.rules import build
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Record
from loxodrome.rules.fuzz.search import CHECKS


def arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the source and replay options to lox."""
    parser = commands.add_parser("fuzz", help=__doc__, description=__doc__)
    parser.add_argument("source", type=Path, help="rule in rules/ or folder with schema.toml")
    parser.add_argument("--schema", type=Path, help="schema.toml for a compiled .wasm file")
    parser.add_argument("--against", help="another rule, compiled .wasm, or 'cmd:program args' (JSON stdin/stdout)")
    parser.add_argument("--differences", type=Path, help="JSON file of intentional differences")
    parser.add_argument("--tolerance-mm", type=float, default=0.0, help="absolute length tolerance in comparisons")
    parser.add_argument("--seed", type=int, default=1, help="unsigned 64-bit seed (default 1)")
    parser.add_argument("--cases", type=int, default=64, help="maps per rule (default 64)")
    parser.add_argument("--seconds", type=float, default=19.0, help="total wall time including builds (default 19)")
    parser.add_argument("--faulty", action="store_true", help="damage a row on each map")
    parser.add_argument("--skip", action="append", default=[], metavar="[RULE=]CHECK", help=", ".join(CHECKS))
    parser.add_argument(
        "--json", action="store_true", help="include exact rows, both answers and all uncovered branches"
    )


def run(args: argparse.Namespace) -> int:
    """Bound the whole command, including a stalled build, rule or reference."""
    deadline = monotonic() + args.seconds
    if not 0 <= args.seed < 2**64 or not 1 <= args.cases <= 2**32:
        raise SchemaError("use an unsigned 64-bit --seed and a positive --cases up to 2^32")
    if not math.isfinite(args.seconds) or args.seconds <= 0:
        raise SchemaError("--seconds must be positive and finite")
    if not math.isfinite(args.tolerance_mm) or args.tolerance_mm < 0:
        raise SchemaError("--tolerance-mm must be nonnegative and finite")
    for check in args.skip:
        if check.split("=")[-1] not in CHECKS:
            raise SchemaError(f"unknown check {check}, choose from {', '.join(CHECKS)}")
    source = build._relative(args.source)
    if source.name == "schema.toml":
        source = source.parent
    if source.is_dir() and source.name == "rules" and (source.parent / "schema.toml").is_file():
        source = source.parent
    if args.schema and (args.schema.name != "schema.toml" or not args.schema.is_file()):
        raise SchemaError("give an existing schema.toml with --schema")
    if (
        args.schema
        and source.suffix != ".wasm"
        and args.schema.resolve().parent != (source if source.is_dir() else source.parent.parent).resolve()
    ):
        raise SchemaError("sources use the schema.toml beside rules/")
    if source.is_dir():
        files = build._rules(source)
    else:
        files = [source]
    if not args.against and (args.differences or args.tolerance_mm):
        raise SchemaError("--differences and --tolerance-mm need --against")
    if args.against and len(files) != 1:
        raise SchemaError("--against compares one rule at a time")
    reference, command = None, None
    if args.against:
        if (
            not args.against.startswith("cmd:")
            and Path(args.against).suffix in (".py", ".ts", ".rs", ".wasm")
            and (Path(args.against).is_file() or " " not in args.against)
        ):
            reference = args.against
        else:
            try:
                command = shlex.split(args.against.removeprefix("cmd:"))
            except ValueError as error:
                raise SchemaError(str(error)) from None
            if not command:
                raise SchemaError("give a command after cmd:")
    intended = []
    if args.differences:
        try:
            intended = compare.allowed(json.loads(args.differences.read_text(encoding="utf-8")))
        except ValueError as error:
            raise SchemaError(f"{args.differences} {error}") from None
    options = {
        "seed": args.seed,
        "deadline": deadline - 0.15,
        "cases": args.cases,
        "skip": args.skip,
        "faulty": args.faulty,
        "schema": str(args.schema) if args.schema else None,
        "reference": reference,
        "command": command,
        "tolerance_mm": args.tolerance_mm,
        "allowed": intended,
    }
    reports = []
    for file in files:
        report = _worker(file, options, deadline) | {"file": str(file)}
        if not args.json:
            _print(report)
        reports.append(report)
    if args.json:
        print(json.dumps({"seed": args.seed, "rules": reports}, ensure_ascii=False))
    if any("error" in r or "incomplete" in r for r in reports):
        return 2
    return int(any("failure" in r for r in reports))


def _worker(file: Path, options: Record, deadline: float) -> Record:
    if monotonic() >= deadline:
        return {"incomplete": "no time left to start this rule"}
    with subprocess.Popen(
        [sys.executable, "-m", "loxodrome.rules.fuzz.worker", str(file)],
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=os.name == "posix",
    ) as process:
        try:
            text, _ = process.communicate(json.dumps(options), timeout=max(0.01, deadline - monotonic()))
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            if os.name == "posix":
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            if isinstance(error, KeyboardInterrupt):
                raise
            return {"incomplete": "time expired while building or judging, use --seconds for a longer run"}
        if process.returncode:
            return {"error": f"worker exited {process.returncode}"}
        try:
            return dict(json.loads(text))
        except json.JSONDecodeError:
            return {"error": "the rule build wrote unexpected output"}


def _print(report: Record) -> None:
    if "error" in report or "rule" not in report:
        print(report["file"], report.get("error", report.get("incomplete")), file=sys.stderr)
        return
    print(f"{report['rule']}   seed {report['seed']}   {report['cases']} maps")
    print("  " + ", ".join(f"{n} {key}" for key, n in report["checks"].items()))
    if report["faulty"]:
        print("  each map includes a schema finding")
    if report["untried"]:
        print("  not exercised", ", ".join(report["untried"]))
    if report["skipped"]:
        print("  skipped", ", ".join(report["skipped"]))
    if report["intended"]:
        print("  intended differences", report["intended"])
    if failure := report.get("failure"):
        print(f"  case {failure['index']}   {failure['check']} failed")
        if change := failure.get("change"):
            print("  changed", change["part"], change.get("key", ""))
        if undo := failure.get("undo"):
            print("  renamed", ", ".join(f"{old} to {new}" for new, old in undo.items()))
        if failure.get("omitted"):
            print("  left out", failure["omitted"])
        if failure["check"] == "selected":
            print("  selected only", failure["selected"], "on the complete map")
            if failure["keys"]:
                print("  no answer for", *failure["keys"])
        if failure["check"] == "window":
            print("  passes only in the window", *failure["keys"])
            print("  window rows", json.dumps(failure["changed"]))
        for difference in failure.get("differences", []):
            print(" ", json.dumps(difference))
        for field in ("actual", "expected"):
            if value := failure[field]:
                print(
                    " ",
                    field,
                    json.dumps(
                        value.get("stopped")
                        or {
                            k: v
                            for k, v in value.items()
                            if v and k in ("findings", "gaps", "passed", "not_in_data", "holes")
                        }
                    ),
                )
        if failure.get("proposed_gap"):
            print("  check the proposed gap reason before keeping the example")
        for line in failure.get("imports", []):
            print(line)
        print(failure["example"])
        if not failure["minimal"] and "error" not in failure:
            print("  time ran out while shrinking")
    _numbers(report["literals"])
    for kind in ("exceptions", "branches"):
        seen = report[kind]
        print(f"  reached {seen['total'] - len(seen['missing'])}/{seen['total']} {kind}")
        for missing in seen["missing"]:
            print("    missed", missing)
        if seen.get("incomplete"):
            print("    incomplete on", seen["incomplete"], "maps")
    if "incomplete" in report:
        print("  incomplete", report["incomplete"])


def _numbers(report: Record) -> None:
    if reason := report.get("unavailable"):
        print("  source numbers unavailable,", reason)
        return
    targets = sum(n["drawings"] == 5 for n in report["numbers"])
    print(f"  drew all five cases for {targets}/{report['total']} source numbers")
    if reason := report.get("skipped") or report.get("incomplete"):
        print("  example checks,", reason)
    else:
        print(f"  tested {report['tested']}/{report['total']} source numbers against examples")
    for number in report["numbers"]:
        location = f"{number['file']}:{number['line']}:{number['column']}"
        text = f"{number['count']:g} {number['unit'] or number['of']}"
        if number["drawings"] < 5:
            print(f"    {location} {text} reached {number['drawings']}/5 cases")
        if errors := number.get("untried"):
            print(f"    {location} {text} incomplete", *errors)
        if accepted := number.get("accepted"):
            label = "no example touches" if len(accepted) == 2 else "partly covered"
            if errors:
                label = "incomplete"
            values = ", ".join(f"{v:g}" for v in accepted)
            print(f"    {location} {label} {text}, examples also accept {values}")
            for suggestion in number.get("suggestions", []):
                alternatives = ", ".join(f"{v:g}" for v in suggestion["alternatives"])
                print(f"    check the current answer before using this example to rule out {alternatives}")
                for line in suggestion.get("imports", []):
                    print(line)
                print(suggestion["example"])
