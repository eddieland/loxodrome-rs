"""Plain words shared by the terminal and the offline page."""

from __future__ import annotations

import json
from typing import Any, Iterator

Record = dict[str, Any]

PLAN_DISTANCES = {"place_distance", "distance_to_thing", "thing_distance", "border_distance"}

STATUS = {
    "gap": "Gap · no verdict",
    "pass": "Pass",
    "skip": "Skipped",
    "finding": "Finding",
    "off": "Switched off",
    "schema": "Schema finding",
    "stopped": "Rule stopped",
    "refused": "Map refused",
    "unknown_rule": "Unknown rule",
    "unknown_id": "Unknown id",
    "not_judged": "Nobody judged this key",
    "no_comparison": "No comparison for this key",
}
SENSE = {"at_most": "at most", "at_least": "at least", "below": "less than", "above": "more than"}


def lines(result: Record) -> Iterator[str]:
    """Show all occurrences of this one key in order."""
    yield f"{STATUS[result['status']]}   {result['key']}"
    if result.get("text"):
        yield "Rule · " + result["text"]
    yield from context(result)
    for i, answer in enumerate(result.get("occurrences", []), 1):
        if len(result["occurrences"]) > 1:
            yield f"\nOccurrence {i} · {STATUS[answer['status']]}"
        for heading, items in sections(answer):
            if items:
                yield heading
                yield from ("  " + item for item in items)


def context(result: Record) -> Iterator[str]:
    """State run scope, trial status and any absence the engine can establish."""
    if warning := result.get("warning"):
        yield "Warning · " + warning
    if left := result.get("left_out"):
        yield "Warning · " + left["why"]
    if result.get("trial"):
        yield "On trial. This result does not count."
    if result.get("problem"):
        yield _problem(result["problem"])
    if result.get("why"):
        yield result["why"]
    if stop := result.get("stop"):
        for row in stop["rows"]:
            where = "example" if "example" in stop else f"row {row.get('row', '?')}"
            yield f"{row['kind']} {row['id']} · {where} · " + json.dumps(row.get("values", {}), ensure_ascii=False)
        yield from _stack(stop)
    if result.get("unknown"):
        yield "No row found for " + ", ".join(map(_value, result["unknown"])) + "."
    status = result["status"]
    if status in ("no_comparison", "not_judged", "off", "unknown_rule", "unknown_id", "stopped"):
        yield {
            "no_comparison": "The rule reached the judged ends but recorded no comparison for this key.",
            "not_judged": "No matching job was recorded. Check the kind, links and supplied tables.",
            "off": "The settings disabled this check.",
            "unknown_rule": "No matching rule was loaded.",
            "unknown_id": "Check the ids and the extent of the map.",
            "stopped": "All answers of this rule were discarded.",
        }[status] + " This is not a pass."
    yield f"Map {result['map']}" + (f" · profile {result['profile']}" if result["profile"] else "")


def _stack(source: Record) -> Iterator[str]:
    for frame in source.get("stack", []):
        yield f"  {frame['name']} · " + _location(frame)
    if source.get("help"):
        yield source["help"]


def sections(a: Record) -> Iterator[tuple[str, list[str]]]:
    """Keep the verdict, measurement, limits, next check and evidence together."""
    if "gap" in a:
        yield "Missing", list(_gap(a))
    yield "Measurement" if a.get("readings") else "Decision", list(_measurement(a))
    yield "Limits here", list(_limits(a))
    yield "What would change the answer", list(_change(a))
    yield "What the rule read", list(_reads(a))
    code = a.get("code")
    if code:
        sites = [r["name"] + " · " + _location(r["code"]) for r in a.get("readings", []) if r.get("code")]
        heading = "Gap recorded at" if a["status"] == "gap" else "Answer formed at"
        yield heading, [_location(code), *sites, *_stack(code)]
    elif a.get("source_help"):
        yield "Source", [a["source_help"]]


def amount(value: Any, unit: str = "", full: bool = False) -> str:
    """Keep the digits of a full reading in its original unit."""
    number = _value(value, full)
    return f"{number} {unit}" if unit else number


def full_readings(a: Record) -> bool:
    """Does this comparison need all the digits, including on the plan?"""
    return any(r.get("comparison") == "exact" for r in a.get("readings", []))


def point(p: Record) -> str:
    """Map order, longitude first."""
    name = f"{p['id']} " if "id" in p else ""
    return f"{name}({p['lon_ndeg']}, {p['lat_ndeg']})"


def _measurement(a: Record) -> Iterator[str]:
    if a["status"] == "skip":
        yield a["reason"]
    if a.get("finding", {}).get("reason"):
        yield f"{a['finding']['severity'].capitalize()} · {a['finding']['reason']}"
    elif a.get("finding"):
        reported = a["finding"]["limit"]
        yield f"{a['finding']['severity'].capitalize()} · reported against {reported['name']}"
        if reported.get("certain") is False:
            yield "A finding is certain. Which limit applies is still unknown."
    for i, r in enumerate(a.get("readings", [])):
        if "measured" in r:
            prefix = ""
            if i == 0 and "bound" in a:
                b = a["bound"]
                prefix = "at least " if b["direction"] == "lower" else "at most "
                yield f"{b['direction'].capitalize()} bound only · {b['reason']} on {b['about']}"
            action = "Measured" if r["unit"] else "Counted"
            mode = f" ({r['comparison']})" if r.get("comparison") else ""
            value = amount(r["measured"], r["unit"], r.get("comparison") == "exact")
            yield f"{action} {prefix}{value} against {r['name']}{mode}"
    for read in a.get("reads", []):
        if "drawn_mm" in read:
            exact = amount(read["value"], "mm", full_readings(a))
            drawn = amount(read["drawn_mm"], "mm")
            yield f"{distance_label(read)} is {exact}. The rounded map points are {drawn} apart."
    pins = []
    if a.get("no_place"):
        yield "No map pin. The kinds in this key have no geometry."
    if a.get("at"):
        label = "Marked" if a["explicit"] else "Default map pin (first position only)"
        pins.append(f"{label} {point(a['at'])}")
    pins.extend(f"{k} {point(v)}" for k, v in a.get("shown", {}).items())
    if pins:
        yield " · ".join(pins) + " (longitude, latitude in nanodegrees)"


def condition(r: Record, limit: Record) -> str:
    """The passing side of a comparison, including equality."""
    v = amount(limit["value"], r["unit"])
    if "upper" in limit:
        return f"at most {v} or at least {amount(limit['upper']['value'], r['unit'])}"
    return f"{SENSE[r['sense']]} {v}"


def _limits(a: Record) -> Iterator[str]:
    ends = a.get("ends", [])
    if len(ends) > 1 and a.get("readings"):
        yield "Both ends must clear their active limits. Either can cause a finding."
    for end in ends:
        cases = end["cases"]
        for case in cases:
            subject = end["id"]
            if len(cases) > 1:
                tests = [
                    f"{p} = {', '.join(map(_value, v))}" if v else f"{p} takes the default"
                    for p, v in case["when"].items()
                    if any(c["when"][p] != v for c in cases)
                ]
                subject += " if " + " and ".join(tests)
            if case.get("switch"):
                switch = case["switch"]
                state = "Disabled" if switch["value"] else "Enabled"
                yield f"{subject} · {state} by " + _origin(switch)
            if case.get("off") or case.get("result") == "off":
                continue
            for i, (r, limit) in enumerate(zip(a.get("readings", []), case.get("limits", []))):
                comparison = f"{subject} · Requires {condition(r, limit)}."
                if "result" in limit and "measured" in r:
                    result = {"pass": "passes", "finding": "fails", "gap": "leaves the answer open"}[limit["result"]]
                    bound = a.get("bound", {}).get("direction") if i == 0 else None
                    prefix = {"lower": "At least ", "upper": "At most "}.get(str(bound), "")
                    value = amount(r["measured"], r["unit"], r.get("comparison") == "exact")
                    comparison += f" {prefix}{value} {result}."
                yield comparison
                yield "  " + _origin(limit)
                if "upper" in limit:
                    yield "  " + _origin(limit["upper"])


def _origin(limit: Record) -> str:
    source = limit.get("source")
    label = str(limit["name"])
    if label == "off":
        label += " = " + _value(limit["value"])
    if "where" in limit:
        selector = ", ".join(f"{p} = {_value(v)}" for p, v in limit["where"].items())
        label += f" · exception {limit['exception']} for {selector}"
    if not source:
        return label + " · source unrecorded"
    label += " · " + source["layer"] + " " + _location(source)
    if source.get("shared"):
        label += " · shared " + source["shared"]
    if source.get("why"):
        label += " · " + source["why"]
    return str(label)


def _change(a: Record) -> Iterator[str]:
    status = a["status"]
    if status == "gap":
        g = a["gap"]
        why = g["reason"]
        if why == "schema":
            yield "Correct the reported data and judge again. The invalid or missing data prevents this measurement."
        elif why == "outside_coverage":
            yield f"Extend the verified {g['about']} survey to cover the whole search."
        elif why == "missing_table":
            yield f"Supply the {g['about']} table. Use [] only if it is known to be empty."
        elif why in ("missing_link", "missing_value", "not_in_data", "missing_height", "unknown_incoming"):
            yield "Supply the missing observation and judge again."
        elif why in ("cannot_measure", "arithmetic", "too_short"):
            yield "The rule could not take this measurement. Check the recorded inputs before judging again."
        elif why == "horizon":
            yield "The rule stopped measuring at its declared horizon."
        else:
            yield "The rule gave no verdict. No change is established."
        if a.get("alternatives"):
            m = a["missing"]
            for outcome in a["alternatives"]:
                status = STATUS[outcome["status"]]
                detail = outcome.get("reason") or outcome.get("why")
                if detail:
                    status += " · " + detail
                yield f"If {m['id']}.{m['property']} = {_value(outcome['value'])} → {status}"
        elif not any("measured" in r for r in a.get("readings", [])):
            yield "The resulting measurement is unknown."
            yield from _possibilities(a)
        return
    if status not in ("pass", "finding") or "changes" not in a:
        return
    goal = "pass" if status == "finding" else "produce a finding"
    changes = a["changes"]
    if a.get("together"):
        changes = a["together"]
        if a.get("bound"):
            yield "Complete the missing survey. The exact change is unknown."
        elif len(changes) > 1:
            yield "All of these changes are needed together."
    if not changes:
        if a.get("bound"):
            yield "Complete the measurement first. Moving this bound alone cannot prove the opposite verdict."
        else:
            which = "reading" if full_readings(a) else "rounded reading"
            yield f"No single {which} can reverse this verdict with all others fixed."
        yield from _edit(a)
        return
    if status == "finding":
        for read in a["reads"]:
            if read["op"] == "knows_height" and read.get("value") is False:
                yield "Check the missing height at " + point(read["at"]) + "."
    for i, change in enumerate(changes):
        delta = change["delta"]
        lead = "Or" if i and not a.get("together") else "To " + goal + ","
        name = " for " + change["name"] if len(a["readings"]) > 1 else ""
        full = change.get("comparison") == "exact"
        target = amount(change["to"], change["unit"], full)
        if a.get("bound") and a.get("together") and change["name"] == a["readings"][0]["name"]:
            distance = amount(abs(delta), change["unit"], full)
            yield f"{lead} aim for a complete reading of {target}. The known bound is already {distance} away."
            continue
        direction = "increase" if delta > 0 else "decrease"
        quantity = "rounded measurement" if change["unit"] else "count"
        if full:
            distance = amount(abs(delta), change["unit"], True)
            yield f"{lead} one possible target{name} is {target} ({distance} {direction})."
        else:
            yield f"{lead} {direction} the {quantity}{name} by {amount(abs(delta), change['unit'])}, to {target}."
    yield from _edit(a)


def _edit(a: Record) -> Iterator[str]:
    """A target for the result does not identify the inputs that one should change."""
    yield "The exact map edit is unknown. Recheck the comparison and its limits after any edit."
    reads = a["reads"]
    # A count does not identify entries to remove. Keep every actual lookup
    # below, including repeated ids at different indices.
    for read in reads:
        if read["op"] in ("written", "link_count") and read["known"] and read["value"] > 1:
            name = f"{read['id']}.{read['property']}"
            yield f"The rule read the size of {name} ({read['value']} entries). The count cannot say which to change."
            return
    # Show the inputs of a calculation without guessing the formula from
    # matching values. The evidence section retains the full trace.
    inputs = []
    for read in reads:
        if read["op"] in ("number_of", "text_of", "geometry_length", "line_length", "geometry_height", "vertex_height"):
            if read.get("known") is False:
                continue
            if read["op"] in ("number_of", "text_of"):
                inputs.append(f"{read['id']}.{_read(read, full_readings(a))}")
            elif read["op"] in ("geometry_length", "line_length"):
                label = "constructed line" if read.get("constructed") else str(read["id"])
                inputs.append(f"length of {label} = {amount(read['value'], read['unit'], full_readings(a))}")
            else:
                inputs.append(_read(read, full_readings(a)))
    if 1 < len(inputs) <= 3:
        yield "The rule read " + ", ".join(inputs[:-1]) + " and " + inputs[-1] + "."


def _possibilities(a: Record) -> Iterator[str]:
    # These are conditional comparisons, never predictions of what a
    # repaired map will contain, or even that it will emit this key.
    if len(a.get("ends", [])) != 1 or len(a.get("readings", [])) != 1:
        return
    cases = a["ends"][0]["cases"]
    if len(cases) != 1 or not cases[0].get("limits"):
        return
    limit = cases[0]["limits"][0]
    r = a["readings"][0]
    edge = amount(limit["value"], r["unit"])
    if r["sense"] == "band":
        fail = "between " + edge + " and " + amount(limit["upper"]["value"], r["unit"]) + " (exclusive)"
    else:
        fail = {"at_most": ">", "at_least": "<", "above": "≤", "below": "≥"}[r["sense"]] + " " + edge
    yield f"If compared under this limit, a reading {condition(r, limit)} passes. A reading {fail} fails."


def _problem(problem: Record) -> str:
    return str(problem.get("detail") or problem.get("text") or problem.get("expected")) + f" [{problem['key']}]"


def _gap(a: Record) -> Iterator[str]:
    gap, m = a["gap"], a["missing"]
    yield f"{gap['reason']} · {gap['about']}"
    if a.get("problem"):
        yield _problem(a["problem"])
    if "id" in m:
        row = f"{m['kind']} row {m['row']} · " if "row" in m else ""
        prop = "." + m["property"] if m.get("property") else ""
        at = f" at {point(m['at'])}" if m.get("at") else ""
        yield row + m["id"] + prop + (" height" if m.get("sample") else "") + at
        if m.get("sample"):
            yield "Survey this height. The limit applies to the rule’s measurement."


def _location(source: Record) -> str:
    return f"{source['file']}:{source['line']}"


def _value(value: Any, full: bool = False) -> str:
    if not full and isinstance(value, float):
        return f"{value:.6f}".rstrip("0").rstrip(".")
    return json.dumps(value, ensure_ascii=False)


def _reads(a: Record) -> Iterator[str]:
    reads = a.get("reads", [])
    if not reads and a.get("readings"):
        yield "No map reads were recorded for this comparison."
    full = full_readings(a)
    by_id: dict[str, list[str]] = {}
    for r in reads:
        label = _read(r, full)
        if r.get("code"):
            label += " · " + _location(r["code"])
        by_id.setdefault(r.get("id") or "Rule", []).append(label)
    locations = {t["id"]: f"{t['kind']} row {t['row']}" for t in a["things"] if "row" in t}
    for name, items in by_id.items():
        yield name + (" · " + locations[name] if name in locations else "")
        yield from ("  " + item for item in items)
    if any(
        r.get("constructed") and r["op"] not in ("position_count", "line_extend") and not r.get("points") for r in reads
    ):
        yield "The route of a constructed line is unknown from these reads."
    if sum(r["op"] in PLAN_DISTANCES for r in reads) > 1 and not a.get("shown"):
        yield "The trace leaves open which distances determined the answer."


def distance_label(r: Record) -> str:
    """Name the operands even when both closest points are at the same place."""
    op = r["op"]
    start = r.get("id") or "the constructed line"
    end = r.get("other") or "the constructed line"
    if op == "thing_distance":
        return f"Shortest distance between drawings {start} and {end}"
    place = f"the place on {start}" if r.get("id") else "the place"
    if op == "border_distance":
        return f"Distance from {place} to the border of {end}"
    if op == "distance_to_thing":
        return f"Distance from {place} to drawing {end}"
    return "Plan distance"


def _read(r: Record, full: bool) -> str:
    op = r["op"]
    value = "unknown" if r.get("known") is False else _value(r.get("value"), full)
    if r.get("unit") and value != "unknown":
        value += " " + r["unit"]
    prop = str(r.get("property", ""))
    if op == "selector":
        known = ", ".join(map(_value, r["values"])) if r["values"] else "null"
        return prop + " = " + (known if r["known"] else "unknown") + " (selector)"
    if op == "parent":
        return f"{prop} = {value} (direct link)"
    if op == "incoming":
        return f"{prop} in source row order = {value}"
    if op == "links_to":
        return f"{prop} names {r['other']} = {value}"
    if op == "precedes":
        return f"comes before {r['other']} = {value}"
    if op in ("each", "number_of", "text_of", "rule_also", "link_at", "link_count", "written", "rule_input"):
        if op in ("link_count", "written"):
            prop += " entries"
        if op == "link_at":
            prop += f"[{r['index']}]"
        if op == "rule_input":
            return f"input {prop} = {value} · " + _origin({"name": prop, "source": r["source"]})
        return f"{prop} = {value}"
    at = point(r["at"]) if r.get("at") else ""
    to = point(r["to"]) if r.get("to") else ""
    if op in (
        "near_place",
        "near_thing",
        "near_place_drawn",
        "near_place_if_covered",
        "near_thing_drawn",
        "near_thing_if_covered",
    ):
        selected = "selected " if r.get("selected") else ""
        center = " of " + at if at else ""
        return f"{', '.join(r['tables'])} within {r['within_mm']} mm{center} · {selected}{value}"
    if op in ("crossings", "own_crossings"):
        label = "selected crossing" if r.get("selected") else "crossings"
        if r.get("constructed"):
            label = "constructed line · " + label
        other = "constructed line" if r.get("other_points") else str(r.get("other", "itself"))
        return label + " with " + other + " · " + (", ".join(map(point, r["value"])) or "none")
    if op == "line_extend":
        return f"constructed line · vertex {value} at {at}" if r["known"] else f"cannot add {at} to constructed line"
    if op == "emit_begin":
        return "check at " + at
    if op == "along_change":
        return "height change over " + amount(r["over_mm"], "mm")
    if op == "along_open":
        return f"{r['field']} profile along {value} and {_value(r['right'])}"
    if op in ("along_read", "along_stat"):
        label = str(r["how"])
        if "offset_mm" in r:
            label += " " + amount(r["offset_mm"], "mm")
        return label + (f" = {value}" if op == "along_stat" else "")
    if op == "turn_deg":
        return f"turn from {r['before']}° to {r['after']}° = {value}"
    if op == "left_of":
        return f"offset of {point(r['point'])} left of {at} to {to} = {value}"
    if op in ("geometry_height", "vertex_height", "knows_height"):
        label = "height known" if op == "knows_height" else "height"
        return f"{label} at {at} = {value}"
    label = str(op).replace("_", " ")
    if op in ("line_length", "geometry_length"):
        label = "length along the line"
    if op == "reading_length":
        if r["after"]:
            label = "distance along"
        elif r.get("field") == "change":
            label = "height change"
        elif r.get("field") == "above":
            label = "height difference"
        elif r.get("field") == "height":
            label = "height"
    if op in PLAN_DISTANCES:
        label = f"{distance_label(r)} = {value}"
        if at and to:
            label += f" · {at}" if r["value"] == 0 else f" · {at} to {to}"
        return label
    if r.get("constructed"):
        label = "constructed line · " + label
    if at:
        label += " " + at
    if to:
        label += " to " + to
    if "value" in r:
        label += " = " + value
    return label
