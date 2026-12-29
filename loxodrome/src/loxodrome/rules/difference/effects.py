"""Separate a changed input from other edits by replay, never by evaluating rule text."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from loxodrome.rules.errors import SchemaError

Record = dict[str, Any]


@dataclass(frozen=True)
class Effect:
    """A map edit and the visits it could not reproduce by itself."""

    field: tuple[str, str] | None = None
    excluded: tuple[frozenset[int], frozenset[int]] = (frozenset(), frozenset())


@dataclass(frozen=True)
class _Edit:
    table: str
    id: str
    field: str
    points: tuple[int, ...] = ()
    axis: int = 0

    def exchange(self, m: Record, other: Record) -> None:
        row = next(r for r in m[self.table] if r["id"] == self.id)
        if self.points:
            for index in self.points:
                row[self.field][index][self.axis] = other[self.field][index][self.axis]
        elif self.field in other:
            row[self.field] = other[self.field]
        else:
            row.pop(self.field, None)


def _edits(a: Record, b: Record, table: str, id_: str) -> list[_Edit]:
    edits = []
    missing = object()
    for key in sorted(a.keys() | b.keys()):
        x, y = a.get(key, missing), b.get(key, missing)
        if x == y and type(x) is type(y):
            continue
        if (
            key == "geometry"
            and isinstance(x, list)
            and isinstance(y, list)
            and len(x) == len(y)
            and all(
                isinstance(p, list) and isinstance(q, list) and len(p) == len(q) and len(p) in (2, 3)
                for p, q in zip(x, y)
            )
        ):
            # Keep a translation of the entire line intact. Independent
            # changes to its vertices (including heights) get separate runs.
            for axis in range(3):
                indices = tuple(i for i, (p, q) in enumerate(zip(x, y)) if axis < len(p) and p[axis] != q[axis])
                if not indices:
                    continue
                if (
                    len(indices) == len(x)
                    and all(isinstance(p[axis], int) for p in x + y)
                    and len({q[axis] - p[axis] for p, q in zip(x, y)}) == 1
                ):
                    edits.append(_Edit(table, id_, key, indices, axis))
                else:
                    edits.extend(_Edit(table, id_, key, (i,), axis) for i in indices)
        else:
            edits.append(_Edit(table, id_, key))
    return edits


def isolate(records: list[Record], sides: list[Record]) -> Effect:
    """Exchange one map edit at a time. Require the other verdict in both directions."""
    from .record import observe

    if records[0]["rows"] == records[1]["rows"]:
        return Effect()
    schema = json.loads(records[0]["build"]["layout"])
    names = {kind["name"] for kind in schema["kinds"]}
    data = [s["map"] for s in sides]
    rows = [{(n, r["id"]): r for n in names for r in m.get(n) or []} for m in data]
    edits = [
        edit for key in sorted(rows[0].keys() & rows[1].keys()) for edit in _edits(rows[0][key], rows[1][key], *key)
    ]
    if not edits:
        return Effect()
    if len(edits) > 16:
        raise SchemaError("Too many map edits to isolate one decision.")
    effects = []
    for edit in edits:
        mixed = []
        for i in (1, 0):
            m = deepcopy(data[i])
            edit.exchange(m, rows[1 - i][edit.table, edit.id])
            # Reuse a verified replay only for the entire opposite map,
            # including units, coverage, table presence and row order.
            target = records[1 - i]["evidence"]
            trial = target if m == data[1 - i] else observe(records[i], json.dumps(m))
            if outcomes(trial) != outcomes(target):
                break
            mixed.append(trial)
        else:
            # mixed[0] is the edited map with this one change undone.
            # Do not substitute a value that includes another edit.
            excluded = (_unmatched(records[0]["evidence"], mixed[0]), _unmatched(records[1]["evidence"], mixed[1]))
            effects.append(Effect((edit.id, edit.field), excluded))
    if len(effects) != 1:
        raise SchemaError("No unique map edit reproduced both verdicts in isolation.")
    return effects[0]


def _unmatched(original: Record, trial: Record) -> frozenset[int]:
    def reads(run: Record) -> dict[str, list[tuple[int, Any]]]:
        sites: dict[str, list[tuple[int, Any]]] = defaultdict(list)
        for i, e in enumerate(run.get("events", [])):
            if e["kind"] == "read":
                key = json.dumps(
                    [e.get(k) for k in ("op", "call", "id", "property", "index", "other", "code")], sort_keys=True
                )
                sites[key].append((i, (e.get("known"), e.get("value"), e.get("values"))))
        return sites

    if original is trial:
        return frozenset()
    mixed = reads(trial)
    return frozenset(
        i
        for site, events in reads(original).items()
        for j, (i, value) in enumerate(events)
        if len(events) != len(mixed[site]) or value != mixed[site][j][1]
    )


def outcomes(evidence: Record) -> Counter[tuple[Any, ...]]:
    """Preserve repetitions and gap reasons. An absent finding never proves a pass."""
    if "occurrences" not in evidence:
        raise SchemaError("An experimental replay did not finish. No line can be verified.")
    answers = evidence["occurrences"] or [{"status": evidence["status"]}]
    # A finding on another limit is not a successful replay of this one.
    return Counter(
        (
            outcome(a),
            tuple(
                (end["id"], limit["name"], limit.get("result"))
                for end in a.get("ends", [])
                for case in end["cases"]
                for limit in case.get("limits", [])
            ),
        )
        for a in answers
    )


def outcome(answer: Record) -> tuple[Any, ...]:
    """The verdict and the reason that prevented one, if any."""
    gap = answer.get("gap") or {}
    return answer["status"], gap.get("reason"), gap.get("about"), gap.get("cause")
