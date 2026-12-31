"""Apply a person's reviewed limits to regular findings, leaving both reports intact."""

from __future__ import annotations

import argparse
import json
import math
import tomllib
from collections import defaultdict
from copy import copy
from pathlib import Path
from typing import Any

from loxodrome.rules.errors import SchemaError

Record = dict[str, Any]


def judge(args: argparse.Namespace) -> int:
    """Apply review after judge and keep have recorded the original findings."""
    from loxodrome.rules import build
    from loxodrome.rules.shadow.display import label_for, notices, review_lines

    if args.spill:
        raise SchemaError("Review needs the whole report in memory. Omit --spill with --accepted.")
    if args.keep and args.keep.resolve() == args.accepted.resolve():
        raise SchemaError("Keep the run separate from the accepted findings.")
    entries = load(args.accepted)
    full = copy(args)
    full.structured, full.json, full.force_text = True, True, False
    status = build.run(full)
    if "findings" not in full.result:
        return status
    args.result = full.result
    args.review = review(full.result, entries)
    if not args.structured:
        for line in notices("active", full.result):
            print(line)
        for line in review_lines("active", args.review):
            print(line)
        for role, part in (("active", full.result), ("trial", full.result["tried"])):
            for field, state in (("gaps", "gap"), ("skipped", "skipped"), ("findings", "finding")):
                if field == "findings" and role == "active":
                    continue
                for item in part.get(field, []):
                    print(f"{role}  {item['key']}  {label_for([dict(item, state=state)])}")
    return 0 if status == 4 and not args.review["outstanding"] else status


def load(file: Path) -> list[Record]:
    """Read explicit, counted allowances. Reject mistakes before any judgement."""
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8"))
        if data.keys() != {"accepted"} or not isinstance(data["accepted"], list):
            raise ValueError("Give a list of [[accepted]] findings.")
        entries: list[Record] = data["accepted"]
        seen = set()
        for index, entry in enumerate(entries, 1):
            error = _error(entry)
            if error:
                raise ValueError(f"Entry {index}. {error}")
            identity = _group(entry["key"], entry["limit"], entry["reading"])
            if identity in seen:
                raise ValueError(f"Entry {index} repeats an allowance. Use count for repetitions.")
            seen.add(identity)
        return entries
    except ValueError as wrong:
        raise SchemaError(f"{file}: {wrong}") from None


def review(report: Record, entries: list[Record]) -> Record:
    """Spend each allowance at most once. Match the worst readings first, in either direction."""
    allowances: dict[str, list[tuple[float, int]]] = defaultdict(list)
    for i, entry in enumerate(entries):
        group, order = _group(entry["key"], entry["limit"], entry["reading"])
        allowances[group].append((order, i))
    remaining = [entry["count"] for entry in entries]
    readings: dict[str, list[tuple[float, int]]] = defaultdict(list)
    for i, finding in enumerate(report["findings"]):
        match = _observation(finding)
        if match and match[0] in allowances:
            readings[match[0]].append((match[1], i))

    accepted: set[int] = set()
    for group, items in readings.items():
        available = sorted(allowances[group])
        for order, i in sorted(items, reverse=True):
            if not available:
                break
            maximum, j = available[-1]
            if order <= maximum:
                accepted.add(i)
                remaining[j] -= 1
                if not remaining[j]:
                    available.pop()
    return dict(
        accepted=[f for i, f in enumerate(report["findings"]) if i in accepted],
        outstanding=[f for i, f in enumerate(report["findings"]) if i not in accepted],
        unused=[dict(e, count=n) for e, n in zip(entries, remaining, strict=True) if n],
    )


def _number(value: object) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _error(entry: Record) -> str:
    if not isinstance(entry, dict) or entry.keys() != {"key", "limit", "reading", "count"}:
        return "Give exactly key, limit, reading and count."
    if not isinstance(entry["key"], str) or not entry["key"].strip():
        return "Give a full finding key."
    if type(entry["count"]) is not int or entry["count"] < 1:
        return "Use a positive whole count."
    limit = entry["limit"]
    if limit == "decision":
        return "" if isinstance(entry["reading"], str) and entry["reading"] else "Give the literal reason as reading."
    if not _number(entry["reading"]):
        return "Give a finite numeric reading."
    if not isinstance(limit, dict) or not {"name", "unit", "value"} <= limit.keys():
        return "Give the limit name, value and unit."
    edge = {"name", "value", "where"}
    if (
        limit.keys()
        - edge
        - {"unit", "comparison", "round_to", "break_at", "upper", "bound", "certain", "alternatives"}
    ):
        return "Unknown limit field."
    if not isinstance(limit["unit"], str) or not _valid_edge(limit):
        return "Give a limit name, whole value, unit and any selector values as text."
    if "upper" in limit:
        upper = limit["upper"]
        if (
            not isinstance(upper, dict)
            or upper.keys() - edge
            or not _valid_edge(upper)
            or upper["value"] <= limit["value"]
        ):
            return "Give the upper name and a value above the lower end."
    alternatives = limit.get("alternatives", [])
    if not isinstance(alternatives, list) or not all(isinstance(v, str) for v in alternatives):
        return "Give alternatives as a list of limit names."
    if limit.get("bound", "lower") not in ("lower", "upper") or type(limit.get("certain", True)) is not bool:
        return "Check bound and certain."
    if not _number(limit.get("round_to", 1)) or limit.get("round_to", 1) <= 0:
        return "Give a positive rounding step."
    if (
        limit.get("comparison", "rounded") not in ("rounded", "exact", "count")
        or type(limit.get("break_at", False)) is not bool
    ):
        return "Check comparison and break_at."
    return ""


def _valid_edge(limit: Record) -> bool:
    where = limit.get("where", {})
    return (
        isinstance(limit.get("name"), str)
        and bool(limit["name"])
        and type(limit.get("value")) is int
        and isinstance(where, dict)
        and all(isinstance(v, str) for v in where.values())
    )


def _observation(finding: Record) -> tuple[str, float] | None:
    if "measured" not in finding:
        if "reason" in finding:
            return _group(finding["key"], "decision", finding["reason"])
        return None
    limit = dict(finding["limit"], unit=finding["unit"])
    if "bound" in finding:
        limit["bound"] = finding["bound"]
    return _group(finding["key"], limit, finding["measured"])


def _group(key: str, limit: Any, reading: Any) -> tuple[str, float]:
    # A finding above a ceiling worsens as it rises. Below a floor it
    # worsens as it falls. Never infer direction from a limit's spelling.
    if limit == "decision":
        return json.dumps([key, limit, reading]), 0
    held: Record = {"where": {}, "certain": True, "alternatives": [], **limit}
    if "upper" in held:
        held["upper"] = {"where": {}, **held["upper"]}
    if "upper" in held or "bound" in held or not held["certain"] or held["alternatives"]:
        # There is no single direction of improvement for this evidence.
        if isinstance(reading, float) and reading.is_integer():
            reading = int(reading)
        return json.dumps([key, held, reading], sort_keys=True), 0
    direction = 1 if reading > held["value"] else -1 if reading < held["value"] else 0
    return json.dumps([key, held, direction], sort_keys=True), direction * reading
