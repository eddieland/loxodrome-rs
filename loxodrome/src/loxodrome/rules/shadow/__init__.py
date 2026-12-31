"""Judge two folders on one map and compare the evidence for each key."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import accepted, core
from loxodrome.rules.errors import SchemaError

from .compare import Record, compare
from .display import lines


def run(args: argparse.Namespace) -> int:
    """Use judge's own builds, diagnostics and exits on a single snapshot."""
    if args.html:
        target = args.html.resolve()
        if any(target == file.resolve() for file in _inputs(args)):
            raise SchemaError("Choose a separate output file for the comparison.")
    entries = accepted.load(args.accepted) if args.accepted else None
    rows = args.map.read_bytes()
    digest = core.digest(rows)
    with TemporaryDirectory(prefix="lox_shadow_") as private:
        snapshot = Path(private).resolve() / "map.json"
        snapshot.write_bytes(rows)
        active = _judge(args.active, snapshot, digest)
        candidate = _judge(args.candidate, snapshot, digest)
    result = compare(active, candidate)
    result.update(active=active, candidate=candidate, map_digest=digest)
    status = int(active["cli"]["exit"])
    if entries is not None:
        result["review"] = {role: accepted.review(result[role], entries) for role in ("active", "candidate")}
        if status == 4 and not result["review"]["active"]["outstanding"]:
            status = 0
    args.result = result
    for role in ("active", "candidate"):
        # The child's suggested command points into the private directory.
        cli = result[role]["cli"]
        cli["next"] = "lox help judge"
        for issue in cli["problems"]:
            if issue.get("file") == str(snapshot):
                issue["file"] = str(args.map)
            args.issues.append(dict(issue, message=f"{role}: {issue['message']}"))
    if args.html:
        from loxodrome.rules.folder import write_text

        from .page import page

        write_text(args.html, page(result, args.map.name, status))
        result["file"] = str(args.html)
    if not args.structured:
        print("\n".join(lines(result, status)))
    return status


def _inputs(args: argparse.Namespace) -> Iterator[Path]:
    yield args.map
    if args.accepted:
        yield args.accepted
    for folder in (args.active, args.candidate):
        for pattern in ("*.toml", "*.py", "rules/*.py", "rules/*.toml", "measures/*.wasm"):
            yield from folder.glob(pattern)


def _judge(folder: Path, snapshot: Path, digest: str) -> Record:
    # Separate interpreters isolate imports, in particular two projects
    # that both use "from kinds import Post" and the same helper names.
    if not (folder / "schema.toml").is_file():
        raise SchemaError(f"{folder} has no schema.toml")
    local = any(
        re.search(rb"(?m)^\s*(?:from\s+kinds\s+import|import\s+kinds\b)", file.read_bytes())
        for file in (folder / "rules").glob("*.py")
    )
    command = [sys.executable, "-m", "loxodrome.rules.command"]
    flags = ["--json", "judge", "--record-passes", "--record-skips", f"--map={snapshot}", "--"]
    child = subprocess.run(
        [*command, *flags, "." if local else str(folder)], cwd=folder if local else None, stdout=subprocess.PIPE
    )
    if child.returncode == 130:
        raise KeyboardInterrupt
    try:
        report: Record = json.loads(child.stdout)
    except ValueError:
        raise SchemaError(f"{folder}: judge gave no readable report (exit {child.returncode}).") from None
    if child.returncode not in (0, 1, 3, 4) or "findings" not in report:
        why = " ".join(issue["message"] for issue in report["cli"]["problems"])
        raise SchemaError(f"{folder}: {why or 'judge gave no report'}")
    if report.get("map_digest", digest) != digest:
        raise SchemaError(f"{folder}: the map changed during judgement.")
    return report
