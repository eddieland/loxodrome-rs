"""Compare multisets of answers. A repeated link can repeat even a key."""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from typing import Any

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.maps import Record


def findings(report: Any, default_unit: str) -> Record:
    """Validate a command's answer before comparing any keys or readings."""
    if isinstance(report, list):
        report = {"findings": report}
    if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
        raise SchemaError("expected a JSON array of findings or an object with findings")
    if report.get("problems") or report.get("stopped") or report.get("error"):
        raise SchemaError("refused the map or stopped")
    findings = []
    for item in report["findings"]:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str) or not item["key"]:
            raise SchemaError("each finding needs a key")
        if "reason" in item:
            reason = item["reason"]
            if (
                not isinstance(reason, str)
                or not reason.strip()
                or len(reason.encode("utf-8", "surrogatepass")) > 512
                or any(ord(c) < 32 or 127 <= ord(c) <= 159 or 0xD800 <= ord(c) <= 0xDFFF for c in reason)
                or {"unit", "measured", "limit", "bound", "delta"} & item.keys()
            ):
                raise SchemaError("a decision finding needs a reason alone, up to 512 UTF-8 bytes")
            entry = {"key": item["key"], "reason": reason}
        elif _number(item.get("measured")) and isinstance(item.get("unit", ""), str):
            entry = {"key": item["key"], "measured": item["measured"], "unit": item.get("unit", default_unit)}
        else:
            raise SchemaError("each finding needs a key and a finite measured number or a reason")
        if "no_place" in item:
            if item["no_place"] is not True or item.get("at", False) is not None:
                raise SchemaError("no_place requires true and a null pin")
            entry["no_place"] = True
        if "at" in item and item["at"] is None:
            entry["at"] = None
        elif "at" in item:
            point = item["at"]
            if not isinstance(point, dict) or not all(
                type(point.get(n)) is int and abs(point[n]) <= bound
                for n, bound in (("lon_ndeg", 180_000_000_000), ("lat_ndeg", 90_000_000_000))
            ):
                raise SchemaError("a finding's at needs integer lon_ndeg and lat_ndeg")
            entry["at"] = point
        findings.append(entry)
    return {"findings": findings}


def _number(value: Any) -> bool:
    return type(value) in (int, float) and abs(value) <= sys.float_info.max and math.isfinite(value)


def differences(
    actual: Record, expected: Record, lengths: dict[str, float], tolerance_mm: float, external: bool
) -> list[Record]:
    """Compare exact keys, units and multiplicity, converting only lengths."""

    def readings(report: Record) -> dict[str, list[tuple[str, float | str]]]:
        found: dict[str, list[tuple[str, float | str]]] = defaultdict(list)
        for item in report["findings"]:
            if "reason" in item:
                found[item["key"]].append(("fail", item["reason"]))
                continue
            value, unit = item["measured"], item.get("unit", "")
            if unit in lengths:
                value, unit = value * lengths[unit] / 1000, "mm"
            if not external and item.get("bound"):
                unit = f"{item['bound']} {unit}".strip()
            found[item["key"]].append((unit, value))
        if not external:
            for key in report.get("passed", []):
                found[key].append(("passed", 0))
            for skip in report.get("skipped", []):
                found[skip["key"]].append(("skip", skip["reason"]))
            for gap in report["gaps"]:
                found[gap["key"]].append((f"gap {gap['reason']}", 0))
            for column, count in report["not_in_data"].items():
                found[f"absent {column}"].append(("count", count))
        return found

    def order(pair: tuple[str, float | str]) -> tuple[str, bool, float | str]:
        return pair[0], isinstance(pair[1], str), pair[1]

    def differs(unit: str, x: float | str, y: float | str) -> bool:
        if isinstance(x, str) or isinstance(y, str):
            return x != y
        return abs(x - y) > (tolerance_mm if unit in ("mm", "lower mm", "upper mm") else 0)

    left, right = readings(actual), readings(expected)
    wrong = []
    for key in sorted(left.keys() | right.keys()):
        a, b = sorted(left[key], key=order), sorted(right[key], key=order)
        if len(a) != len(b) or any(u != v or differs(u, x, y) for (u, x), (v, y) in zip(a, b)):
            wrong.append({"key": key, "actual": [list(x) for x in a], "expected": [list(x) for x in b]})
    return wrong


def answers(report: Record, undo: dict[str, str] | None = None) -> Record:
    """Undo an id permutation, without changing text fields or link multiplicity."""

    def restore(key: str) -> str:
        if undo is None:
            return key
        return re.sub(r"(?<=[/@])[^/@#]+", lambda m: undo.get(m[0], m[0]), key)

    result: Record = {"not_in_data": report["not_in_data"], "passed": sorted(map(restore, report.get("passed", [])))}
    for group in ("findings", "gaps", "skipped"):
        if group not in report:
            continue
        items = deepcopy(report[group])
        for item in items:
            if undo is not None:
                item["key"] = restore(item["key"])
                item["subjects"] = [undo.get(s, s) for s in item["subjects"]]
                # If two rows are missing, the engine can legitimately name
                # the lexically first one. Keep the reason and judgement.
                item.pop("about", None)
                if group == "gaps":
                    # Only the names visited before an early stop are available.
                    item["subjects"] = []
            # Names supplied for a reader are a set. The key fixes the roles.
            item["subjects"].sort()
        result[group] = sorted(items, key=lambda x: json.dumps(x, sort_keys=True))
    return result


def change(before: Record, after: Record, undo: dict[str, str] | None) -> Record | None:
    """Identify the same disagreement during reduction, even as the numbers get smaller."""
    a, b = answers(before, {} if undo else None), answers(after, undo)
    if a == b:
        return None
    if wrong := differences(a, b, {}, 0, False):
        first = wrong[0]
        # Preserve pass vs gap, finding vs gap, a changed number or a duplicate.
        sides = [[entry[0] for entry in first[k]] for k in ("actual", "expected")]
        return {
            "key": first["key"],
            "part": "measurement"
            if sides[0] == sides[1] and not {"fail", "skip"}.intersection(sides[0])
            else "verdict",
            "units": sides,
        }
    if undo:
        # A tie can move pins or change the things named for a reader.
        # The key fixes the partners. Preserve the limit, its selectors,
        # severity and all other parts of the verdict, including repeats.
        def decisions(report: Record) -> Counter[str]:
            return Counter(
                json.dumps({k: v for k, v in f.items() if k not in ("at", "shown", "subjects")}, sort_keys=True)
                for f in report["findings"]
            )

        if decisions(a) == decisions(b) and a["gaps"] == b["gaps"]:
            return {"part": "presentation"}
    return {"part": "details"}


def window(whole: Record, part: Record) -> list[str]:
    """Every passing occurrence needs a matching pass, even on repeated links."""
    return sorted((Counter(part["passed"]) - Counter(whole["passed"])).elements())


def _part(name: str) -> str:
    return name.replace("%", "%25").replace("/", "%2F").replace("@", "%40").replace("#", "%23")


def _keys(report: Record) -> set[str]:
    return set(report["passed"]) | {x["key"] for part in ("findings", "gaps", "skipped") for x in report.get(part, [])}


def selections(whole: Record, rule: str) -> dict[str, set[str]]:
    """Require an answer only for observed judgements of mutually compared partners."""
    wanted: dict[str, set[str]] = defaultdict(set)
    keys = _keys(whole)
    for a, b in whole.get("pairs", []):
        for first, second in ((a, b), (b, a)):
            pair = f"{_part(rule)}/{_part(first)}@{_part(second)}"
            for key in keys:
                if key.partition("#")[0] == pair:
                    wanted[a].add(key)
                    wanted[b].add(key)
    return dict(sorted(wanted.items()))


def silent(wanted: set[str], selected: Record) -> list[str]:
    """One ownership gap covers every station of that pair."""
    answered = _keys(selected)
    gaps = {g["key"] for g in selected["gaps"]}
    return sorted(key for key in wanted - answered if key.partition("#")[0] not in gaps)


def flips(before: Record, after: Record) -> list[str]:
    """All contradictions for a rule that never asks what is known."""
    return sorted(key for group in omissions(before, after) for key in group)


def omissions(before: Record, after: Record) -> tuple[list[str], list[str], list[str]]:
    """Separate findings replaced by passes, lost silently and newly raised."""

    def found(report: Record) -> Counter[str]:
        return Counter(x["key"] for x in report["findings"])

    def unknown(key: str, report: Record) -> bool:
        if report["not_in_data"]:
            # The aggregate has no per-subject information.
            return True
        return any(
            key == g["key"] or key.startswith((g["key"] + "@", g["key"] + "/", g["key"] + "#")) for g in report["gaps"]
        )

    a, b = found(before), found(after)
    # Repeated links can share a key. A pass that was already there
    # cannot explain a finding disappearing on another occurrence.
    new_passes: Counter[str] = Counter(after.get("passed", [])) - Counter(before.get("passed", []))
    passed, unseen = [], []
    for key in sorted(a - b):
        if new_passes[key]:
            passed.append(key)
        elif not unknown(key, after):
            unseen.append(key)
    raised = [key for key in sorted(b - a) if not unknown(key, before)]
    return passed, unseen, raised


def unexplained(before: Record, after: Record, owner: str, unseen: list[str]) -> list[str]:
    """Which lost findings have no surviving breach on the same search?"""
    judged = {f["key"].partition("@")[0] for f in after["findings"]}
    explained = {
        f["key"]
        for f in before["findings"]
        if f["key"].partition("@")[0] in judged and f["key"].partition("@")[2].partition("#")[0] == _part(owner)
    }
    return [key for key in unseen if key not in explained]


def allowed(value: Any) -> list[Record]:
    """Accept only concrete differences. A bare key cannot excuse a new measurement."""
    if not isinstance(value, list):
        raise SchemaError("--differences expects a JSON list")
    for entry in value:
        if (
            not isinstance(entry, dict)
            or set(entry) != {"key", "actual", "expected"}
            or not isinstance(entry["key"], str)
            or not all(isinstance(entry[k], list) for k in ("actual", "expected"))
            or not all(
                isinstance(v, list)
                and len(v) == 2
                and isinstance(v[0], str)
                and (_number(v[1]) or (v[0] in ("fail", "skip") and isinstance(v[1], str) and bool(v[1].strip())))
                for v in entry["actual"] + entry["expected"]
            )
        ):
            raise SchemaError("copy key, actual and expected from a reported difference")
    return value
