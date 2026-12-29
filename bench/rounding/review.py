"""List full-reading changes from compiled modules and audit Python sources without editing."""

from __future__ import annotations

import argparse
import ast
import csv
import json
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from compare import decide, oracle


def inspect(root: Path) -> Iterator[list[Any]]:
    """Find candidate sites to review, without importing the rules."""
    for path in sorted((root / "rules").glob("*.py")):
        tree = ast.parse(path.read_text())
        for func in tree.body:
            if not isinstance(func, ast.FunctionDef):
                continue
            for node in ast.walk(func):
                if isinstance(node, ast.Compare):
                    kind = "compare"
                elif isinstance(node, ast.Call):
                    name = ast.unparse(node.func).split(".")[-1]
                    if name not in ("rounded", "round", "max", "min", "sorted", "near", "near_if_covered"):
                        continue
                    kind = name
                else:
                    continue
                yield [str(path), node.lineno, kind, ast.unparse(node)]


def main() -> None:
    """Run the experiment from the checkout root."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, nargs="+")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("files", nargs="*", type=Path, help="layout, map and modules")
    args = parser.parse_args()
    if args.audit:
        import sys

        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(["source", "line", "review", "expression"])
        for root in args.audit:
            w.writerows(inspect(root))
        return
    if len(args.files) < 3:
        parser.error("supply layout, map and modules")
    from corpus import run

    layout, path, *modules = args.files
    details = {}
    trace, stats, _ = run("review", layout, modules, path, args.profile, details)
    seen = Counter()
    for drawn, key, slots, ends, bound, actual in trace:
        rule = key.split("/")[0]
        seen[drawn, key] += 1
        full = decide("B", rule, slots, ends, bound)
        assert full == oracle(slots, ends, bound)
        if not drawn:
            entry = details[rule]
            entry["map_calls"] += 1
            entry["changes"] = (entry["changes"] or 0) + int(full != actual)
        if full != actual:
            print(
                json.dumps(
                    dict(
                        source="example" if drawn else str(path),
                        key=key,
                        occurrence=seen[drawn, key],
                        old=actual,
                        full=full,
                        readings=slots,
                        bound=bound,
                        ends=ends,
                    )
                )
            )
    print(
        json.dumps(
            dict(
                stats=stats,
                rules=details,
                warning="Review rules with no comparisons, skipped paths and source arithmetic.",
            )
        )
    )


if __name__ == "__main__":
    main()
