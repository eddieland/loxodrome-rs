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
from collections.abc import Generator
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any, TextIO

from loxodrome.rules import build
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.files import UNKNOWN, Files, named
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Record
from loxodrome.rules.fuzz.search import CHECKS


def arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the source and replay options to lox."""
    parser = commands.add_parser("fuzz", help=__doc__, description=__doc__)
    parser.set_defaults(structured=False)
    parser.add_argument("source", type=Path, help="rule in rules/ or folder with schema.toml")
    parser.add_argument("--schema", type=Path, help="schema.toml for a compiled .wasm file")
    parser.add_argument(
        "--against", help="rule, .wasm, 'cmd:program args' per map, or 'stream:program args' for JSON lines with IDs"
    )
    parser.add_argument(
        "--reference-seconds",
        type=float,
        help="seconds per command reply, within --seconds (default 3 for cmd:, remaining budget for stream:)",
    )
    parser.add_argument("--differences", type=Path, help="JSON file of intentional differences")
    parser.add_argument("--tolerance-mm", type=float, default=0.0, help="absolute length tolerance in comparisons")
    parser.add_argument("--seed", type=int, default=1, help="unsigned 64-bit seed (default 1)")
    parser.add_argument("--cases", type=int, help="maps per rule (default 64 plus any later exception cases)")
    parser.add_argument(
        "--seconds", type=float, default=19.0, help="time for maps across all rules, excluding builds (default 19)"
    )
    parser.add_argument("--faulty", action="store_true", help="damage a row on each map")
    parser.add_argument("--skip", action="append", default=[], metavar="[RULE=]CHECK", help=", ".join(CHECKS))
    parser.add_argument(
        "--json", action="store_true", help="include exact rows, both answers and all uncovered branches"
    )


def run(args: argparse.Namespace) -> int:
    """Share the search budget across rules. Compilation is outside the clock."""
    if not 0 <= args.seed < 2**64 or (args.cases is not None and not 1 <= args.cases <= 2**32):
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
        table = Files(source)
        files = table.rules()
        # It would be missing from the answer without a word.
        dead = {file: why for file, why in table.unseen(dict.fromkeys(files, "?")).items() if why in UNKNOWN}
        if dead:
            raise SchemaError(
                f"Cannot search {source} without {named(dead)}. Correct what is a rule and remove the rest"
            )
    else:
        files = [source]
    if not args.against and (args.differences or args.tolerance_mm):
        raise SchemaError("--differences and --tolerance-mm need --against")
    if args.against and len(files) != 1:
        raise SchemaError("--against compares one rule at a time")
    reference, command = None, None
    stream = False
    if args.against:
        stream = args.against.startswith("stream:")
        if (
            not args.against.startswith(("cmd:", "stream:"))
            and Path(args.against).suffix in (".py", ".ts", ".rs", ".wasm")
            and (Path(args.against).is_file() or " " not in args.against)
        ):
            reference = args.against
        else:
            try:
                prefix = "stream:" if stream else "cmd:"
                command = shlex.split(args.against.removeprefix(prefix))
            except ValueError as error:
                raise SchemaError(str(error)) from None
            if not command:
                raise SchemaError(f"give a command after {prefix}")
    if args.reference_seconds is not None:
        if not math.isfinite(args.reference_seconds) or args.reference_seconds <= 0:
            raise SchemaError("--reference-seconds must be positive and finite")
        if not command:
            raise SchemaError("--reference-seconds needs a cmd: or stream: reference")
    intended = []
    if args.differences:
        try:
            intended = compare.allowed(json.loads(args.differences.read_text(encoding="utf-8")))
        except ValueError as error:
            raise SchemaError(f"{args.differences} {error}") from None
    options = {
        "seed": args.seed,
        "cases": args.cases or 64,
        "automatic": args.cases is None and not args.faulty,
        "skip": args.skip,
        "faulty": args.faulty,
        "schema": str(args.schema) if args.schema else None,
        "reference": reference,
        "command": command,
        "stream": stream,
        "reference_seconds": args.reference_seconds,
        "tolerance_mm": args.tolerance_mm,
        "allowed": intended,
    }
    reports = []
    remaining = args.seconds
    # The parent owns all files, including a shared private Cargo target.
    # Killing an unresponsive worker cannot bypass cleanup.
    with TemporaryDirectory(prefix="lox_fuzz_") as work:
        for i, file in enumerate(files):
            share = remaining / (len(files) - i)
            print(f"Building {file} (search budget starts after the build)", file=sys.stderr, flush=True)
            progress = Path(work, f"last-{i}.json")
            report, spent = _worker(file, options | {"work": work, "seconds": share, "progress": str(progress)})
            if "incomplete" in report or "timed out" in report.get("error", ""):
                report["seed"] = args.seed
                if progress.is_file() and "action" not in report:
                    # A hard timeout has only the last checkpoint. Prefer the
                    # worker's final counts whenever it returned a report.
                    report = json.loads(progress.read_bytes()) | report
            remaining -= min(share, spent)
            report.update(file=str(file), seconds=share)
            if len(files) > 1:
                report["folder_share"] = True
            if not args.json:
                _print(report)
            reports.append(report)
    if args.structured:
        args.result = {"seed": args.seed, "rules": reports}
    elif args.json:
        print(json.dumps({"seed": args.seed, "rules": reports}, ensure_ascii=False))
    if any("error" in r or "incomplete" in r for r in reports):
        return 2
    return int(any("failure" in r for r in reports))


@contextmanager
def _adopt_descendants() -> Generator[None]:
    """Reap orphaned commands here even in Linux containers whose init never waits."""
    if sys.platform != "linux":
        yield
        return

    import ctypes

    prctl = ctypes.CDLL(None).prctl
    set_subreaper, get_subreaper = 36, 37  # PR_SET_CHILD_SUBREAPER, PR_GET_CHILD_SUBREAPER
    previous = ctypes.c_int()
    change = prctl(get_subreaper, ctypes.byref(previous), 0, 0, 0) == 0 and not previous.value
    if change:
        prctl(set_subreaper, 1, 0, 0, 0)
    try:
        yield
    finally:
        if change:
            prctl(set_subreaper, 0, 0, 0, 0)


@_adopt_descendants()
def _worker(file: Path, options: Record) -> tuple[Record, float]:
    """Wait for a ready rule, then bound even a single long guest call."""
    work = options["work"]
    # pnpm and Node can cache a compilation in the system temp directory.
    # Keep those files under the same lifetime as the module.
    env = dict(os.environ, TMPDIR=work, TEMP=work, TMP=work, NODE_COMPILE_CACHE=str(Path(work) / "node-cache"))
    with subprocess.Popen(
        [sys.executable, "-B", "-m", "loxodrome.rules.fuzz.worker", str(file)],
        env=env,
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=os.name == "posix",
    ) as process:
        start = None
        ready: dict[str, Any] = {}
        try:
            assert process.stdin and process.stdout
            process.stdin.write(json.dumps(options) + "\n")
            process.stdin.flush()
            ready = json.loads(process.stdout.readline())
            if "ready" not in ready:
                return dict(ready), 0.0
            start = monotonic()
            text, _ = process.communicate("start\n", timeout=options["seconds"])
            elapsed = monotonic() - start
            if process.returncode:
                return {"error": f"worker exited {process.returncode}"}, elapsed
            return dict(json.loads(text)), elapsed
        except subprocess.TimeoutExpired:
            against = f" against {shlex.join(options['command'])}" if options.get("command") else ""
            return {
                "rule": ready["ready"],
                "incomplete": f"time expired judging a map{against}, use --seconds for a longer run",
            }, options["seconds"]
        except (BrokenPipeError, json.JSONDecodeError):
            return {"error": "worker exited or wrote unexpected output"}, monotonic() - start if start else 0.0
        finally:
            # Reference descendants inherit the worker group. A reference can
            # time out and leave children even when the worker exits normally.
            if os.name == "posix":
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                # Only wait for adopted children of this worker's group.
                with suppress(ChildProcessError):
                    while True:
                        os.waitpid(-process.pid, 0)
            else:
                process.kill()


def _print(report: Record) -> None:
    share = f"   folder share {report['seconds']:.3f} s" if report.get("folder_share") else ""
    if "error" in report or "checks" not in report:
        print(report["file"], report.get("error", report.get("incomplete")), share, file=sys.stderr)
        if "cases" in report:
            print(f"  {report['cases']} maps   {report['refused']} refused", file=sys.stderr)
        if last := report.get("last"):
            _replay(report, last, sys.stderr)
        elif "seed" in report:
            print(f"  seed {report['seed']}   no map reached the judge", file=sys.stderr)
        return
    status = "incomplete" if "incomplete" in report else "failed" if "failure" in report else "complete"
    refused = report.get("refused", 0)
    print(f"{report['rule']}   seed {report['seed']}   {report['cases']} maps   {refused} refused{share}   {status}")
    if first := report.get("first_refusal"):
        print(f"  first refusal at case {first['index']}", first["finding"]["rule"])
    for check, count in report.get("refused_checks", {}).items():
        print(f"  {count} refused by the schema during {check}")
    for kind in ("exceptions", "branches"):
        seen = report[kind]
        label = "branch sides" if kind == "branches" else kind
        print(f"  reached {seen['total'] - len(seen['missing'])}/{seen['total']} {label}")
        if seen.get("incomplete"):
            print("    incomplete on", seen["incomplete"], "maps")
    print("  " + ", ".join(f"{n} {key}" for key, n in report["checks"].items()))
    if report["faulty"]:
        print("  each map includes a schema finding")
    if report["untried"]:
        print("  not exercised", ", ".join(report["untried"]))
    if report["skipped"]:
        print("  skipped", ", ".join(report["skipped"]))
    if report["intended"]:
        print("  intended differences", report["intended"])
    for item in report["advice"]:
        if item["check"] == "ids":
            print(f"  advice   ids case {item['index']}   renaming changed only pins or displayed names")
        else:
            message = (
                "a fault goes unseen when the value is missing"
                if item["direction"] == "unseen"
                else "this rule tests what is known and raises a finding when the value is missing"
            )
            print(f"  advice   omit case {item['index']}   left out {item['omitted']}   {message}")
            for side in ("before", "after"):
                print(
                    "   ",
                    side,
                    json.dumps(
                        {
                            k: item[side][k]
                            for k in ("findings", "passed", "gaps", "not_in_data", "skipped")
                            if k in item[side]
                        }
                    ),
                )
    if failure := report.get("failure"):
        print(f"  case {failure['index']}   {failure['check']} failed")
        if change := failure.get("change"):
            print("  changed", change["part"], change.get("key", ""))
        if undo := failure.get("undo"):
            print("  renamed", ", ".join(f"{old} to {new}" for new, old in undo.items()))
        if hint := failure.get("hint"):
            print(" ", hint)
        if failure.get("omitted"):
            print("  left out", failure["omitted"])
        if failure["check"] == "stop" and failure["example"]:
            _replay(report, failure, sys.stdout)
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
                            if v and k in ("findings", "gaps", "passed", "skipped", "not_in_data", "holes", "invalid")
                        }
                    ),
                )
        if failure.get("proposed_gap") and failure["example"]:
            print("  check the proposed gap reason before keeping the example")
        for line in failure.get("imports", []):
            print(line)
        if failure["example"]:
            print(failure["example"])
        if not failure["minimal"] and "error" not in failure:
            print("  time ran out while shrinking")
    _numbers(report["literals"])
    for kind in ("exceptions", "branches"):
        missed = report[kind]["missing"]
        for missing in missed[:5]:
            print("    missed", missing)
        if len(missed) > 5:
            label = "branch sides" if kind == "branches" else kind
            print(f"    {len(missed) - 5} more missed {label}, use --json for the full list")
    if "incomplete" in report:
        # The JSON reason includes every selector. The list above is bounded.
        print("  incomplete", "unreached exceptions" if "action" in report else report["incomplete"])
        if action := report.get("action"):
            print(" ", action)
        elif failure and failure["example"] == "":
            print("  Run again with --json and read failure.map for the failing map.")
        elif last := report.get("last"):
            _replay(report, last, sys.stdout)


def _replay(report: Record, last: Record, output: TextIO) -> None:
    seed, index = report["seed"], last["index"]
    print(f"  seed {seed}   case {index}   {last.get('mode', 'whole')} map", file=output)
    name = f"fuzz-{seed}-{index}.json"
    rows = shlex.quote(json.dumps(last["map"], separators=(",", ":")))
    save = f"printf '%s\\n' {rows} > {name}"
    rule = Path(report["file"])
    if rule.suffix == ".py":
        save += f" && lox try {shlex.quote(str(rule))} --map {name}"
    elif rule.suffix in (".ts", ".rs"):
        save += f" && make try rule={shlex.quote(str(rule))} map={name}"
    print(save, file=output)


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
