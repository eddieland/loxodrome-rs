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
