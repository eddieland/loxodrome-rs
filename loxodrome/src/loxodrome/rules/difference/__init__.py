"""Compare decisions from two saved WebAssembly runs."""

from __future__ import annotations

import base64
import json
from collections import Counter
from copy import deepcopy
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.explain import _parts
from loxodrome.rules.explain.facts import complete

from .align import _limits, decisions
from .effects import isolate, outcome

Record = dict[str, Any]


def evidence(record: Record) -> Record:
    """The original observed jobs and the engine's comparisons in occurrence order."""
    side = _side(record)
    comparisons: list[Record] = []
    for index, answer in enumerate(side["occurrences"]):
        side.update(index=index, occurrence=answer)
        comparisons.extend(dict(item, occurrence=index) for item in _limits(side))
    return {
        **record["evidence"],
        "format": 1,
        "engine": record["engine"],
        "key": record["key"],
        "comparisons": comparisons,
    }


def compare(before: Record, after: Record) -> Record:
    """Replay both records, align changed outcomes, then verify a smaller witness."""
    from .record import replay, stable
    from .reduce import shrink

    key = before.get("key", "")
    try:
        records = [dict(before), dict(after)]
        if before["key"] != after["key"]:
            raise SchemaError("The keys differ. Include every end, partner and station.")
        if before["engine"] != after["engine"]:
            raise SchemaError("The engine versions differ.")
        for r in records:
            if r["format"] != 1:
                raise SchemaError("Unknown recording format.")
            repeated = replay(r, r["rows"], collect=True)
            r["inputs"] = repeated.pop("inputs", {})
            for name, current in repeated.items():
                if name == "evidence" and stable(current) == stable(r[name]):
                    continue
                if current != r[name]:
                    raise SchemaError(f"The recorded {name} no longer agrees with replay.")
        _compatible(before, after)
        result = _compare(records)
        if result["status"] == "different":
            result = shrink(records, result, _compare)
        return result
    except SchemaError as error:
        return uncertain(str(error), key)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RecursionError, SyntaxError):
        return uncertain("The recordings do not fit this engine. Check the map, rule and profile.", key)


def uncertain(reason: str, key: str = "") -> Record:
    """Never show a best guess as the line that changed a verdict."""
    return {"format": 1, "key": key if isinstance(key, str) else "", "status": "cannot tell", "reason": reason}


def _compatible(a: Record, b: Record) -> None:
    left, right = a["build"], b["build"]
    for field in ("times", "measures", "layout"):
        if left[field] != right[field]:
            raise SchemaError(f"The {field} changed. Rerun both with the same schema, measurements and budgets.")
    for field in ("rule", "version", "link", "trial"):
        if a["evidence"].get(field) != b["evidence"].get(field):
            raise SchemaError(f"The rule {field} changed. Check the two editions.")
    for record in (a, b):
        if record["evidence"]["status"] in ("stopped", "refused", "schema", "unknown_rule"):
            raise SchemaError("A rule stopped or the map or rule was refused. There is no reliable pair of answers.")
    profile = [x["files"].get("profile", {}).get("text", "") for x in (left, right)]
    changed = [
        left["plain"] != right["plain"],
        profile[0] != profile[1],
        json.loads(a["rows"]) != json.loads(b["rows"]),
    ]
    if sum(changed) > 1:
        raise SchemaError("The map, profile or module changed together. Keep two fixed and rerun.")


def _compare(records: list[Record]) -> Record:
    key = records[0]["key"]
    sides = [_side(r) for r in records]
    answers = [s["occurrences"] or [{"status": s["status"]}] for s in sides]
    counts = [Counter(outcome(a) for a in group) for group in answers]
    result: Record = {"format": 1, "key": key}
    if counts[0] == counts[1]:
        return dict(result, status="same", reason="The same outcomes were recorded for this key, including repeats.")
    for i, side in enumerate(sides):
        changed = counts[i] - counts[1 - i]
        if len(changed) != 1:
            raise SchemaError("Repeated links cannot be paired unambiguously.")
        choices = [(j, a) for j, a in enumerate(answers[i]) if outcome(a) in changed]
        index, answer = choices[0]
        if any(a != answer for j, a in choices):
            raise SchemaError("Repeated links give different readings at the same key.")
        side.update(index=index, occurrence=answer, status=answer["status"])
    effect = isolate(records, sides)
    info = decisions(sides[0], sides[1], effect, records)
    if effect.field:
        info["field"] = {"id": effect.field[0], "property": effect.field[1]}
    return dict(result, status="different", before=sides[0], after=sides[1], **info)


def _side(record: Record) -> Record:
    built, key = record["build"], record["key"]
    data = json.loads(record["rows"])
    schema = json.loads(built["layout"])
    answer = deepcopy(record["evidence"])
    if answer["status"] in ("unknown_id", "refused", "stopped", "schema", "unknown_rule") or not isinstance(
        answer.get("occurrences"), list
    ):
        why = answer.get("why") or (answer.get("problem") or {}).get("text")
        raise SchemaError(why or f"{key} has no complete judgement ({answer['status']}).")
    complete(answer, _parts(key)[1], data, schema)
    if answer["status"] == "unknown_id":
        raise SchemaError("The map lacks this key.")
    sources = dict(built["sources"])
    for file in built["files"].values():
        if file["file"] in sources and sources[file["file"]] != file["text"]:
            raise SchemaError("One file name refers to two listings.")
        sources[file["file"]] = file["text"]
    return {
        **answer,
        "map": data,
        "sources": sources,
        "main": built["main"],
        "comparison": json.loads(core.rule_section(base64.b64decode(built["plain"])))["rule"].get("comparison", {}),
        "rule_file": built["files"].get("rule", {}).get("file"),
        "key": key,
        "events": answer.get("events", []),
    }
