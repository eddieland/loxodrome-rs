"""Compare whole judge reports. A key names a group, not an occurrence."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any
from urllib.parse import unquote

Record = dict[str, Any]


def compare(active: Record, candidate: Record, *, measures: bool = True) -> Record:
    """Keep trials apart and never infer a pass from a missing answer.

    `measures` says whether both folders have the same modules of measurements.
    """
    if active.get("problems") or candidate.get("problems"):
        return dict(changes=[], incomplete=True)
    changes: list[Record] = []
    incomplete = False
    modules = [
        {rule: build.get("module") for rule, build in side.get("builds", {}).items()} for side in (active, candidate)
    ]
    for trial in (False, True):
        sides = [report.get("tried", {}) if trial else report for report in (active, candidate)]
        if any(
            side.get(field)
            for side in sides
            for field in ("missing_tables", "unmeasured", "not_in_data", "stopped", "gaps", "skipped")
        ):
            incomplete = True
        left, right = map(_groups, sides)
        stops = [_stops(side) for side in sides]
        for key in sorted(left.keys() | right.keys()):
            before, after = left.get(key, []), right.get(key, [])
            rule = unquote(key.partition("/")[0])
            before = before or stops[0].get(rule, [])
            after = after or stops[1].get(rule, [])
            change = _change(before, after)
            # Of a second broken limit a report has only the name. One module says one thing of one map.
            alone = not any(item.get("limit", {}).get("alternatives") for item in before)
            built = measures and modules[0].get(rule) and modules[0][rule] == modules[1].get(rule)
            if change == "same" and not (alone or built):
                change = "unclear"
            if change == "unclear":
                incomplete = True
            if change:
                changes.append(dict(key=key, trial=trial, change=change, active=before, candidate=after))
    return dict(changes=changes, incomplete=incomplete)


def _stops(report: Record) -> dict[str, list[Record]]:
    # One bad module covers every key of its rule, even a mixed group.
    stops: dict[str, list[Record]] = defaultdict(list)
    for stop in report.get("stopped", []):
        if stop.get("rule") is not None:
            stops[stop["rule"]].append(dict(stop, state="stopped"))
    return stops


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
        return "same" if states == {"finding"} else "unclear"
    if after and after[0]["state"] == "stopped":
        return "stopped"
    if not after or len(after) > 1 or len(before) > 1:
        return "unclear"
    new = after[0]["state"]
    if before and before[0].get("count") != after[0]["count"]:
        return "unclear"
    if new == "gap":
        return "gap"
    if new == "skipped":
        return "skipped"
    was_finding = bool(before) and before[0]["state"] == "finding"
    if new == "finding":
        return "changed" if was_finding else "new"
    return "gone" if was_finding else "unclear"
