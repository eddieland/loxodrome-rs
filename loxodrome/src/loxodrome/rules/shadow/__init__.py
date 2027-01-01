"""Judge two folders on one map and compare the evidence for each key."""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError

from .compare import compare
from .display import lines
from .side import judge


def run(args: argparse.Namespace) -> int:
    """Use judge's own builds, diagnostics and exits on a single snapshot."""
    if args.html:
        target = args.html.resolve()
        if any(target == file.resolve() for file in _inputs(args)):
            raise SchemaError("Choose a separate output file for the comparison.")
    rows = args.map.read_bytes()
    digest = core.digest(rows)
    with TemporaryDirectory(prefix="lox_shadow_") as private:
        snapshot = Path(private).resolve() / "map.json"
        snapshot.write_bytes(rows)
        active = judge(args.active, args.candidate, snapshot)
        candidate = judge(args.candidate, args.active, snapshot)
    measures = [
        {file.name: file.read_bytes() for file in folder.glob("measures/*.wasm")}
        for folder in (args.active, args.candidate)
    ]
    result = compare(active, candidate, measures=measures[0] == measures[1])
    result.update(active=active, candidate=candidate, map_digest=digest)
    status = int(active["cli"]["exit"])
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
    for folder in (args.active, args.candidate):
        for pattern in ("*.toml", "*.py", "rules/*.py", "rules/*.toml", "measures/*.wasm"):
            yield from folder.glob(pattern)
