"""Separate a changed input from other edits by replay, never by evaluating rule text."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

from loxodrome.rules.errors import SchemaError

Record = dict[str, Any]


def isolate(records: list[Record], sides: list[Record]) -> tuple[str, str] | None:
    """Find one field whose exchange reproduces both outcomes, including the readings."""
    if records[0]["rows"] == records[1]["rows"]:
        return None
    schema = json.loads(records[0]["build"]["layout"])
    names = {kind["name"] for kind in schema["kinds"]}
    data = [s["map"] for s in sides]
    rows = [{(n, r["id"]): r for n in names for r in m.get(n) or []} for m in data]
    common = rows[0].keys() & rows[1].keys()
    missing = object()
    fields = []
    for name, id_ in sorted(common):
        a, b = (table[name, id_] for table in rows)
        for field in sorted(a.keys() | b.keys()):
            x, y = a.get(field, missing), b.get(field, missing)
            if x != y or type(x) is not type(y):
                fields.append((name, id_, field))
    if not fields:
        return None
    if len(fields) == 1 and rows[0].keys() == rows[1].keys():
        return fields[0][1], fields[0][2]
    if len(fields) > 16:
        raise SchemaError("Too many map fields changed to isolate one decision.")
    # Undo one change in each direction. A coincidence in one direction,
    # or several different edits that independently flip the result, is ambiguous.
    effects = [(id_, f) for n, id_, f in fields if _reverses(n, id_, f, records, data, rows)]
    if len(effects) != 1:
        raise SchemaError("No single changed field reproduced both answers in isolation.")
    return effects[0]


def _reverses(
    name: str,
    id_: str,
    field: str,
    records: list[Record],
    data: list[Record],
    rows: list[dict[tuple[str, str], Record]],
) -> bool:
    from .record import observe

    for i, record in enumerate(records):
        m = deepcopy(data[i])
        row = next(r for r in m[name] if r["id"] == id_)
        other = rows[1 - i][name, id_]
        if field in other:
            row[field] = other[field]
        else:
            row.pop(field, None)
        evidence = observe(record, json.dumps(m))
        if _result(evidence) != _result(records[1 - i]["evidence"]):
            return False
    return True


def _result(evidence: Record) -> list[Any]:
    return [
        evidence["status"],
        [
            [a.get(k) for k in ("subjects", "readings", "status", "gap", "ends", "bound")]
            for a in evidence.get("occurrences", [])
        ],
    ]


def unchanged_reads(records: list[Record], sides: list[Record], field: tuple[str, str] | None) -> set[str]:
    """When a line moved in plan and height, replay the two mixed drawings.

    If exchanging just the horizontal positions preserves the original
    answers on both sides, only the heights matter. If it swaps both
    answers, only the positions matter. Discard reads which do not vary
    in either experiment with the decisive part exchanged.
    """
    if not field or field[1] != "geometry":
        return set()
    from .record import observe

    copies = [deepcopy(s["map"]) for s in sides]
    lines: list[Any] = [
        next(
            (
                r["geometry"]
                for table in m.values()
                if isinstance(table, list)
                for r in table
                if isinstance(r, dict) and r.get("id") == field[0] and "geometry" in r
            ),
            None,
        )
        for m in copies
    ]
    if not all(isinstance(line, list) and all(isinstance(p, list) and len(p) == 3 for p in line) for line in lines):
        return set()
    left, right = lines
    if len(left) != len(right) or any(all(a[part] == b[part] for a, b in zip(left, right)) for part in (slice(2), 2)):
        return set()
    for a, b in zip(left, right):
        a[:2], b[:2] = b[:2], a[:2]
    mixed = [observe(r, json.dumps(m)) for r, m in zip(records, copies)]
    originals = [r["evidence"] for r in records]
    if list(map(_result, mixed)) == list(map(_result, originals)):
        mixed.reverse()
    elif list(map(_result, mixed)) != list(map(_result, reversed(originals))):
        raise SchemaError("Changing the heights and the plan together left no unique explanation.")

    def values(run: Record, op: str) -> list[Any]:
        return [(e.get("id"), e.get("known"), e.get("value")) for e in run.get("events", []) if e["op"] == op]

    operations = {e["op"] for e in originals[0].get("events", []) if e["kind"] == "read"}
    return {op for op in operations if all(values(x, op) == values(y, op) for x, y in zip(originals, mixed))}
