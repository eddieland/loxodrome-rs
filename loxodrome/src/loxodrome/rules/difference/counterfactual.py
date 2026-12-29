"""Test an observed difference by returning its counterpart to the running guest."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from itertools import combinations
from typing import Any

from loxodrome.rules.errors import SchemaError

from .effects import Effect, outcomes

Record = dict[str, Any]
_NAMES = ("before", "after")
_SITE = ("kind", "op", "code", "offset", "id", "other", "property", "at", "to", "index", "tables")


def decisive(
    records: list[Record], sides: list[Record], steps: list[Record], effect: Effect
) -> tuple[Record, list[int]] | None:
    """Require a unique smallest exchange that flips the verdict in both directions."""
    source = records[0]["build"]["plain"] != records[1]["build"]["plain"]
    if source:
        _pair_insertions(records, sides, steps)
    candidates = []
    structural = []
    for i, step in enumerate(steps):
        a, b = step["before"], step["after"]
        if not a or not b:
            continue
        if step["kind"] == "read":
            if not _changed(a, b, effect):
                continue
            if source and _line(sides[0], a) == _line(sides[1], b):
                continue
            if _direct(a, b, effect.field):
                structural.append(i)
                continue
        elif not (source and step["kind"] == "arithmetic" and _literal(sides, a, b)):
            continue
        if any(_input(r, step[n]) is None for n, r in zip(_NAMES, records)):
            continue
        if _input(records[0], a) != _input(records[1], b):
            candidates.append(i)
    if source:
        for name in _NAMES:
            changed = {
                (e["op"], json.dumps(e["code"], sort_keys=True))
                for i in candidates
                if (e := steps[i][name])["kind"] == "arithmetic"
            }
            for i, step in enumerate(steps):
                e = step[name]
                if e and i not in candidates and (e["op"], json.dumps(e.get("code"), sort_keys=True)) in changed:
                    raise SchemaError("An edited operation has other visits with unpaired or changing operands.")
    if structural:
        # Nulls and links are part of the host state. The field exchange on
        # the real maps is the test here. Require exactly one such read.
        if len(structural) != 1 or candidates:
            raise SchemaError("The exchanged field was read at more than one possible decision.")
        return steps[structural[0]], []
    if len(candidates) > 16:
        raise SchemaError("Too many changed visits to isolate a decision.")
    # Undo an edit everywhere it was used, before attributing it to a
    # particular visit. Two uses can cancel even when replacing just one
    # would flip the result. An edit must group the same visits on both sides.
    groups = [_groups(steps, candidates, name, source) for name in _NAMES]
    if groups[0] != groups[1]:
        raise SchemaError("The two runs used a changed input in different places.")
    trials = 0
    for size in (1, 2, 3):
        found = []
        for group in combinations(groups[0], size):
            visits = sorted(i for edit in group for i in edit)
            pair = [steps[i] for i in visits]
            if size > 1 and not _one_site(pair):
                continue
            trials += 1
            if trials > 32:
                raise SchemaError("Too many possible groups of visits to establish a unique cause.")
            if _reverses(records, pair):
                found.append(visits)
                if len(found) > 1:
                    raise SchemaError("Several exchanges reverse the verdict. No unique deciding visit.")
        if found:
            indices = found[0]
            if len(indices) == 1:
                return steps[indices[0]], []
            if size == 1 and not source:
                singles = [i for i in indices if _reverses(records, [steps[i]])]
                if len(singles) == 1:
                    return steps[singles[0]], []
            if not _one_site([steps[i] for i in indices]):
                raise SchemaError("The readings decide together at several lines. No one line is decisive.")
            return steps[indices[0]], indices
    return None


def _groups(steps: list[Record], indices: list[int], name: str, source: bool) -> list[list[int]]:
    fields = (
        ("kind", "op", "code")
        if source
        else ("kind", "op", "id", "other", "property", "index", "at", "to", "station", "tables", "within_mm")
    )
    groups: dict[str, list[int]] = defaultdict(list)
    for i in indices:
        event = steps[i][name]
        if not source and event["op"] in ("thing_distance", "place_distance"):
            ends = sorted(
                json.dumps([event.get(subject), event.get(place)], sort_keys=True)
                for subject, place in [("id", "at"), ("other", "to")]
            )
            group = json.dumps([event["op"], ends])
        else:
            group = json.dumps([event.get(k) for k in fields], sort_keys=True)
        groups[group].append(i)
    return list(groups.values())


def _changed(a: Record, b: Record, effect: Effect) -> bool:
    field = effect.field
    if (
        a.get("ordinal") in effect.excluded[0]
        or b.get("ordinal") in effect.excluded[1]
        or a["op"] in ("selector", "parent", "rule_also", "each")
    ):
        return False
    if field and a.get("property") and (a.get("id"), a["property"]) != field:
        return False
    if field and not a.get("property") and field[1] != "geometry":
        return False
    return any(a.get(k) != b.get(k) for k in ("known", "value", "values"))


def _direct(a: Record, b: Record, field: tuple[str, str] | None) -> bool:
    if not field or field != (a.get("id"), a.get("property")):
        return False
    return a["op"] == "link_at" or (
        a["op"] in ("number_of", "text_of", "link_count") and (a.get("value") is None or b.get("value") is None)
    )


def _input(record: Record, event: Record) -> Any:
    return record["inputs"].get(str(event.get("ordinal")))


def _one_site(steps: list[Record]) -> bool:
    # Joint claims are only displayed when they fit on the same line
    # and refer to the same subject. Never label an arbitrary member of
    # a set of different source locations as *the* deciding line.
    return all(
        first.get(k) == s[name].get(k)
        for name in _NAMES
        for first in [steps[0][name]]
        for s in steps[1:]
        for k in ("kind", "op", "code", "id", "property", "value")
    )


def _reverses(records: list[Record], pair: list[Record]) -> bool:
    from .record import observe

    for i in (1, 0):
        receiver, donor = records[i], records[1 - i]
        edits = []
        for step in pair:
            event = step[_NAMES[i]]
            raw = receiver["evidence"]["events"]
            index = event["ordinal"]
            site = {k: raw[index][k] for k in _SITE if k in raw[index]}
            visit = sum(
                1
                for j, e in enumerate(raw[:index])
                if str(j) in receiver["inputs"] and all(e.get(k) == v for k, v in site.items())
            )
            edits.append(
                dict(site=site, visit=visit, expected=_input(receiver, event), give=_input(donor, step[_NAMES[1 - i]]))
            )
        trial = observe(receiver, receiver["rows"], experiment=edits)
        if trial.get("experiment", {}).get("applied") != len(edits):
            raise SchemaError("The recorded visits could not be replayed in isolation.")
        if outcomes(trial) != outcomes(donor["evidence"]):
            return False
    return True


def _line(side: Record, event: Record) -> str:
    if not (code := event.get("code")):
        return ""
    text = str(side["sources"][code["file"]].split("\n")[code["line"] - 1])
    marker = "#" if code["file"].endswith(".py") else "//"
    return text.partition(marker)[0].partition("/*")[0].strip()


def _literal(sides: list[Record], a: Record, b: Record) -> bool:
    # A different result downstream of an edit does not identify a
    # changed calculation. Check a direct constant and unchanged input.
    # Do not pair unchanged helper bodies selected by a different caller.
    for i, event in enumerate((a, b)):
        if not event.get("code"):
            return False
        other = sides[1 - i]["sources"].get(event["code"]["file"], "")
        text = _line(sides[i], event)
        if not text or any(
            line.partition("#")[0].partition("//")[0].partition("/*")[0].strip() == text for line in other.split("\n")
        ):
            return False
    if a["kind"] != b["kind"]:
        return True  # paired by _pair_insertions
    if a.get("left") != b.get("left") or a.get("right") == b.get("right"):
        return False
    masked = []
    for i, event in enumerate((a, b)):
        side = sides[i]
        text = _line(side, event)
        operator = {
            "f64.mul": r"(?:\*|\.times\()",
            "f64.add": r"(?:\+|\.plus\()",
            "f64.sub": r"(?:-|\.minus\()",
            "f64.div": r"/",
        }.get(event["op"])
        if not operator or any(c in text for c in ("'", '"', "`")):
            return False
        spans = []
        for m in re.finditer(operator + r"\s*(mm\()?(\d+(?:\.\d+)?)(?![\w.])", text):
            # Match a direct mm literal to the base-unit operand. Never
            # recompute the operation itself or evaluate a saved expression.
            scale = 1000 if m[1] else 1
            if float(m[2]) * scale == event["right"]:
                spans.append(m.span(2))
        if len(spans) != 1:
            return False
        start, end = spans[0]
        masked.append(text[:start] + "#" + text[end:])
    return masked[0] == masked[1]


def _pair_insertions(records: list[Record], sides: list[Record], steps: list[Record]) -> None:
    """Match a new scale factor to the unscaled read on the original line."""
    for step in steps:
        if step["kind"] != "arithmetic" or (step["before"] and step["after"]):
            continue
        i = 0 if step["before"] else 1
        name, other = _NAMES[i], _NAMES[1 - i]
        event = step[name]
        if event["op"] != "f64.mul" or not event.get("code"):
            continue
        text = _line(sides[i], event)
        if any(c in text for c in ("'", '"', "`")):
            continue
        matches = list(re.finditer(r"(?:\s*\*\s*|\.times\()(\d+(?:\.\d+)?)(\)?)", text))
        if len(matches) != 1 or float(matches[0][1]) != event["right"]:
            continue
        match = matches[0]
        end = match.end() if match[0].startswith(".times") else match.end(1)
        plain = text[: match.start()] + text[end:]
        partners = [
            read[other]
            for read in steps
            if read["kind"] == "read"
            and read[name]
            and read[other]
            and read[name].get("code") == event["code"]
            and "ordinal" in read[name]
            and read[name]["ordinal"] < event["ordinal"]
            and _line(sides[1 - i], read[other]) == plain
            and _input(records[i], read[name]) == _input(records[1 - i], read[other]) == event["left"]
        ]
        if len(partners) == 1:
            step[other] = partners[0]
