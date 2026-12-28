"""Only the record command can open author sources."""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

from loxodrome.rules import build
from loxodrome.rules.errors import SchemaError

from . import compare, evidence, uncertain
from .record import capture, compile_rule, load, save
from .view import page, terminal


def run(args: argparse.Namespace) -> int:
    """Exit 0 for an answer, 2 for setup errors or insufficient evidence."""
    if args.command == "record":
        try:
            rows = build._map(args.rule.parent.parent, args.map, "record")
            assert rows is not None
            _separate([args.out], [rows, args.profile, args.rule, args.rule.with_suffix(".toml")])
            built = compile_rule(args.rule, make=args.make)
            use = args.rule.parent.parent
            base = Path(".") if args.rule.suffix == ".py" else use
            _separate(
                [args.out],
                [
                    *(base / f for f in built["sources"]),
                    *(Path(f["file"]) for f in built["files"].values()),
                    use / "budgets.toml",
                    *(use / "measures" / name for name in built["measures"]),
                ],
            )
            record = capture(built, args.key, rows, args.profile)
            observed = evidence(record)
            save(args.out, record)
            print(
                json.dumps(observed, ensure_ascii=False, allow_nan=False, indent=2)
                if args.json
                else f"{args.key} · {observed['status']} · {args.out}"
            )
            return 0
        except (OSError, ValueError, SchemaError, subprocess.CalledProcessError) as error:
            if args.json:
                print(json.dumps(uncertain(str(error), args.key)))
                return 2
            raise SchemaError(f"cannot tell — {error}") from None

    maps = [args.maps / name for name in ("before.json", "after.json")] if args.maps else []
    _separate([*maps, args.html], [args.before, args.after])
    try:
        result = compare(load(args.before), load(args.after))
    except (OSError, SchemaError, ValueError, RecursionError) as error:
        result = uncertain(str(error))
    if args.html:
        args.html.write_text(page(result), encoding="utf-8")
    if args.maps and result["status"] == "different":
        args.maps.mkdir(parents=True, exist_ok=True)
        for which, path in zip(("before", "after"), maps):
            path.write_text(json.dumps(result[which]["map"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) if args.json else terminal(result))
    return 2 if result["status"] == "cannot tell" else 0


def _separate(outputs: list[Path | None], inputs: Sequence[Path | None]) -> None:
    seen = {p.resolve() for p in inputs if p}
    for file in outputs:
        if file:
            if file.resolve() in seen:
                raise SchemaError("Choose separate paths for the inputs and each output.")
            seen.add(file.resolve())
