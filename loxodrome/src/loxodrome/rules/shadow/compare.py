"""Compare whole judge reports. A key names a group, not an occurrence."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any
from urllib.parse import unquote

Record = dict[str, Any]


def compare(active: Record, candidate: Record) -> Record:
    """Keep trials apart and never infer a pass from a missing answer."""
    if active.get("problems") or candidate.get("problems"):
        return dict(changes=[], incomplete=True)
    changes: list[Record] = []
    incomplete = False
    for trial in (False, True):
        sides = [report.get("tried", {}) if trial else report for report in (active, candidate)]
        if any(
            side.get(field)
            for side in sides
            for field in ("missing_tables", "unmeasured", "not_in_data", "stopped", "gaps", "skipped")
        ):
            incomplete = True
        left, right = map(_groups, sides)
        stops = [{s["rule"] for s in side.get("stopped", [])} for side in sides]
        for key in sorted(left.keys() | right.keys()):
            before, after = left.get(key, []), right.get(key, [])
            rule = unquote(key.partition("/")[0])
            if not before and rule in stops[0]:
                before = [dict(state="stopped")]
            if not after and rule in stops[1]:
                after = [dict(state="stopped")]
            change = _change(before, after)
            if change == "review":
                incomplete = True
            if change:
                changes.append(dict(key=key, trial=trial, change=change, active=before, candidate=after))
    return dict(changes=changes, incomplete=incomplete)


def _groups(report: Record) -> dict[str, list[Record]]:
    # Compare every observation except its build version. Retain counts even
    # for coincident crossings that come back in a different order.
    groups: dict[str, dict[str, Record]] = defaultdict(dict)
    for key in report.get("passed", []):
        groups[key].setdefault("pass", dict(state="pass", count=0))["count"] += 1
    for field, state in (("findings", "finding"), ("gaps", "gap"), ("skipped", "skipped")):
        for row in report.get(field, []):
            item = dict(row, state=state)
            item.pop("version", None)
            key = item.pop("key")
            identity = json.dumps(item, sort_keys=True)
            groups[key].setdefault(identity, dict(item, count=0))["count"] += 1
    return {key: [items[i] for i in sorted(items)] for key, items in groups.items()}


def _change(before: list[Record], after: list[Record]) -> str | None:
    if before == after:
        states = {item["state"] for item in after}
        if states == {"pass"}:
            return None
        if states == {"gap"}:
            return "gap"
        if states == {"skipped"}:
            return "skipped"
        return "same" if states == {"finding"} else "review"
    if not after or len(after) > 1 or len(before) > 1:
        return "review"
    new = after[0]["state"]
    if new == "stopped":
        return "stopped"
    if before and before[0].get("count") != after[0]["count"]:
        return "review"
    if new == "gap":
        return "gap"
    if new == "skipped":
        return "skipped"
    was_finding = bool(before) and before[0]["state"] == "finding"
    if new == "finding":
        return "changed" if was_finding else "new"
    return "gone" if was_finding else "review"
