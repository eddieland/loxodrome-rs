"""Shrink rows in lockstep and check every proposed witness in both sandboxes."""

from __future__ import annotations

import json
from collections.abc import Callable
from itertools import combinations
from typing import Any

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.explain import _parts

from .record import observe, replay

Record = dict[str, Any]
_BUDGET = 128


def shrink(records: list[Record], result: Record, compare: Callable[[list[Record]], Record]) -> Record:
    """Search smallest subsets first, falling back to deletion for larger maps."""
    maps = [result[k]["map"] for k in ("before", "after")]
    names = [k["name"] for k in json.loads(records[0]["build"]["layout"])["kinds"]]
    ids = {r["id"] for m in maps for n in names for r in m.get(n) or []}
    required = set(_parts(records[0]["key"])[1]) & ids
    optional = sorted(ids - required)
    checked = 0
    best, retained = result, ids
    target = _signature(result)
    known = [_issues(r) for r in records]

    def try_rows(keep: set[str]) -> bool:
        nonlocal best, retained, checked
        checked += 1
        candidates = []
        try:
            for record, m, issues in zip(records, maps, known):
                smaller = {
                    **m,
                    **{n: [r for r in m[n] if r["id"] in keep] for n in names if isinstance(m.get(n), list)},
                }
                rows = json.dumps(smaller, ensure_ascii=False, allow_nan=False)
                candidate = {**record, "rows": rows, **replay(record, rows, collect=True)}
                if _issues(candidate) - issues:
                    return False
                candidates.append(candidate)
            answer = compare(candidates)
            if answer["status"] != "different" or target != _signature(answer):
                return False
        except (ValueError, SchemaError):
            return False
        best, retained = answer, keep
        return True

    minimum = False
    # Reserve half the budget for a deletion pass when enumeration is large.
    for size in range(len(optional) + 1):
        if checked >= _BUDGET // 2:
            break
        for extra in combinations(optional, size):
            if checked >= _BUDGET // 2:
                break
            if size == len(optional) or try_rows(required.union(extra)):
                minimum = True
                break
        if minimum:
            break
    minimal = minimum
    if not minimum:
        width = max(1, len(optional) // 2)
        while checked < _BUDGET:
            extras = sorted(retained - required)
            for index in range(0, len(extras), width):
                if checked >= _BUDGET:
                    break
                if try_rows(retained.difference(extras[index : index + width])):
                    break
            else:
                if width == 1:
                    minimal = True
                    break
                width = max(1, width // 2)
    best["reduction"] = dict(
        original=len(ids), remaining=len(retained), checks=checked, minimal=minimal, minimum=minimum
    )
    # The judge only draws things it actually read. Also ask for accepted
    # rows kept solely to satisfy links, projected in that same frame.
    if len(retained) <= 32:
        for record, name in zip(records, ("before", "after")):
            _context(record, best[name], names)
    return best


def _context(record: Record, side: Record, names: list[str]) -> None:
    answer = side["occurrence"]
    if not answer.get("origin"):
        return
    rows = side["map"]
    shown = {item["id"] for item in answer["things"]}
    extra = sorted({r["id"] for n in names for r in rows.get(n) or []} - shown)
    if not extra:
        return
    current = observe(record, json.dumps(rows, ensure_ascii=False), context=extra)
    projected = current["occurrences"][side["index"]]
    if projected["origin"] != answer["origin"] or projected["status"] != answer["status"]:
        raise SchemaError("The map frame or answer changed while drawing the remaining rows.")
    answer["things"] = projected["things"]


def _issues(record: Record) -> set[str]:
    return {f["key"] for f in record["report"]["findings"] if f["rule"].startswith("schema.")}


def _signature(data: Record) -> list[Any]:
    first = data["steps"][data["first"]]
    signature: list[Any] = [first["kind"], data.get("field")]
    for name in ("before", "after"):
        answer = data[name]["occurrence"]
        event = first[name]
        signature.extend(
            answer.get(k) for k in ("status", "subjects", "gap", "bound", "readings", "ends", "at", "shown", "explicit")
        )
        signature.extend(
            event.get(k)
            for k in (
                "code",
                "op",
                "id",
                "other",
                "index",
                "at",
                "to",
                "property",
                "value",
                "taken",
                "result",
                "left",
                "right",
            )
        )
    return signature
