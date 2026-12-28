"""Follow the selected comparison back to an observed decision."""

from __future__ import annotations

from collections import defaultdict, deque
from decimal import Decimal
from typing import Any

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.explain.text import STATUS, _read, amount, condition

from .sites import declaration, verified

Record = dict[str, Any]


def decisions(before: Record, after: Record) -> Record:
    """Pair by operation and subject, never by line."""
    steps = _pair(_events(before), _events(after))
    limits = _pair(_limits(before), _limits(after))
    first, reason = _choose(before, after, steps, limits)
    steps.extend(limits)
    for side, name in [(before, "before"), (after, "after")]:
        event = first[name]
        if not event or not verified(side, event.get("code")):
            raise SchemaError(f"The deciding source line {name} the edit is uncertain.")
        side["summary"] = _summary(side, limits, name)
    if len(steps) > 1000:
        raise SchemaError("Too many decisions for one comparison. Choose a more specific key.")
    return {"steps": steps, "first": steps.index(first), "reason": reason}


def _limits(side: Record) -> list[Record]:
    answer = side["occurrence"]
    events: list[Record] = []
    for end in answer.get("ends", []):
        for case in end["cases"]:
            for i, (r, limit) in enumerate(zip(answer.get("readings", []), case.get("limits", []))):
                if "measured" not in r:
                    continue
                unit = r["unit"]
                mode = r.get("comparison", "rounded" if unit else "count")
                value = amount(r["measured"], unit, True)
                bound = answer.get("bound") if not i else None
                if bound:
                    value = ("at least " if bound["direction"] == "lower" else "at most ") + value
                source = verified(side, limit.get("source"))
                label = f"{end['id']} · {r['name']} · {mode} · {condition(r, limit)}"
                if source:
                    label += f" · {source['layer']}" + (" " + source["shared"] if source.get("shared") else "")
                code = verified(side, r.get("code") or answer.get("code"))
                events.append(
                    dict(
                        r,
                        display=value,
                        kind="limit",
                        op=r["name"],
                        id=end["id"],
                        when=case["when"],
                        label=label,
                        code=code,
                        setting=source,
                        comparison=mode,
                        limit=limit["value"],
                        upper=limit.get("upper", {}).get("value"),
                        bound=bound,
                        result=limit["result"],
                    )
                )
    return events


def _events(side: Record) -> list[Record]:
    answer = side["occurrence"]
    reads = answer.get("reads", [])
    events: list[Record] = []
    calls = side["events"]
    wanted = [e for e in calls if e["kind"] == "exit" and e.get("key") == side["key"]]
    stop = wanted[side["index"]] if len(wanted) > side["index"] else None
    # Only an emission's callback and relevant outer reads contribute to its
    # short view. All other emissions remain in the ordered raw recording.
    scoped = "@" in side["key"]
    for r in reads:
        if not calls or scoped or r["op"] in ("selector", "parent"):
            events.append(_reading(side, r))
    if not scoped:
        for ev in calls:
            if stop and ev["call"] != stop["call"]:
                continue
            if ev["kind"] == "exit":
                if ev is stop:
                    break
                continue
            if ev["kind"] == "read":
                events.append(_reading(side, ev))
            elif code := verified(side, ev.get("code")):
                text = side["sources"][code["file"]].split("\n")[code["line"] - 1].strip()
                op, kind = ev["op"], ev["kind"]
                if kind == "arithmetic" and op.startswith("f") and ev.get("result") is not None:
                    # LLVM can sink an operation to a use on a different line.
                    if code["file"].endswith(".rs") and not _operator(text, op):
                        continue
                    label = f"{op} · {ev['left']}, {ev['right']} → {ev['result']} (base units)"
                elif kind == "branch" and text.startswith(("if ", "elif ", "if(", "while ", "match ", "let Some(")):
                    result = ev.get("index", "taken" if ev.get("taken") else "fallthrough")
                    label = f"Wasm {op} · {result}"
                elif kind == "compare" and text.startswith(("if ", "elif ", "while ", "if(")):
                    label = f"{op} · {ev['left']}, {ev['right']} → {ev['result']}"
                else:
                    continue
                events.append(dict(ev, label=label))
    exit_event: Record = dict(
        stop or {},
        kind="exit",
        op="exit",
        result=side["status"],
        code=verified(side, (stop or {}).get("code") or answer.get("code")),
    )
    label = STATUS[side["status"]]
    if exit_event.get("value") is not None:
        label = "Returned " + amount(exit_event["value"], exit_event["unit"], True)
    elif gap := answer.get("gap"):
        label = _gap(gap)
    events.append(dict(exit_event, label=label))
    return events


def _reading(side: Record, event: Record) -> Record:
    prefix = f"{event['id']} · " if event.get("id") else ""
    return dict(event, kind="read", label=prefix + _read(event, True), code=verified(side, event.get("code")))


def _key(event: Record) -> tuple[Any, ...]:
    return tuple(event.get(k) for k in ("kind", "op", "id", "property", "other", "index"))


def _pair(left: list[Record], right: list[Record]) -> list[Record]:
    # Queues preserve multiplicity. A change of visit order by itself
    # never constitutes a decision.
    queues: dict[tuple[Any, ...], deque[int]] = defaultdict(deque)
    for i, e in enumerate(right):
        queues[_key(e)].append(i)
    used = set()
    steps = []
    for e in left:
        queue = queues[_key(e)]
        other = None
        if queue:
            i = queue.popleft()
            used.add(i)
            other = right[i]
        steps.append({"kind": e["kind"], "before": e, "after": other})
    steps.extend({"kind": e["kind"], "before": None, "after": e} for i, e in enumerate(right) if i not in used)
    return steps


def _gap(gap: Record) -> str:
    why = (gap.get("cause") or gap["reason"]).split("/")[0].removeprefix("schema.").replace("_", " ")
    return f"No verdict · {why} · {gap['about']}"


def _summary(side: Record, limits: list[Record], name: str) -> str:
    answer = side["occurrence"]
    if gap := answer.get("gap"):
        missing = answer.get("missing", {})
        prop = missing.get("property")
        return _gap(gap) + (f" · {prop}" if prop else "")
    for step in limits:
        event = step[name]
        if event and event["result"] == side["status"]:
            value, unit = event["display"], event["unit"]
            if event["bound"] or event.get("upper") is not None:
                return f"{value} against {event['label']}."
            raw = [e for e in side["events"] if e["kind"] == "exit" and e.get("key") == side["key"]]
            if raw and event["comparison"] == "rounded" and answer["readings"][0]["name"] == event["name"]:
                original = raw[side["index"]].get("value")
                if original is not None and original != event["measured"]:
                    value = f"{amount(original, unit, True)} rounded to {value}"
            delta = Decimal(str(event["measured"])) - Decimal(str(event["limit"]))
            if delta == 0:
                equality = "passes" if event["result"] == "pass" else "fails"
                return f"{value}. Equality {equality}."
            limit = amount(event["limit"], unit, True)
            where = "above" if delta > 0 else "below"
            by = f"{abs(delta)} {unit}".strip()
            return f"{value} is {by} {where} the {limit} limit."
    return STATUS[side["status"]] + ". No passing comparison was recorded."


def _choose(before: Record, after: Record, steps: list[Record], limits: list[Record]) -> tuple[Record, str]:
    for step in limits:
        a, b = step["before"], step["after"]
        if not a or not b or a["result"] == b["result"]:
            continue
        sense = a["sense"] != b["sense"]
        precision = a["comparison"] != b["comparison"]
        edge = a["limit"] != b["limit"] or a["upper"] != b["upper"]
        if sense or precision:
            if edge or (sense and precision):
                raise SchemaError("Several comparison settings changed at once.")
            for side, event in ((before, a), (after, b)):
                event["code"] = declaration(side, event["name"], exact=precision)
            if precision:
                return step, f"{a['name']} switched from {a['comparison']} to {b['comparison']}."
            old = condition(a, {"value": a["limit"]})
            new = condition(b, {"value": b["limit"]})
            return step, f"The passing condition changed from {old} to {new}."
        if edge and a["measured"] == b["measured"]:
            for side, event in ((before, a), (after, b)):
                event["code"] = event["setting"]
            old, new = (amount(e["limit"], e["unit"]) for e in (a, b))
            return step, f"The reading stayed the same. The limit changed from {old} to {new}."
    for step in steps:
        a, b = step["before"], step["after"]
        if not a or not b or step["kind"] != "read":
            continue
        if (a.get("known"), a.get("value"), a.get("values")) == (b.get("known"), b.get("value"), b.get("values")):
            continue
        if a["op"] in ("selector", "parent"):
            continue
        if a["op"] == "rule_input":
            a["code"], b["code"] = a.get("source"), b.get("source")
        return step, _read_change(a, b)
    for step in steps:
        a, b = step["before"], step["after"]
        if not a or not b or step["kind"] not in ("branch", "compare", "arithmetic"):
            continue
        if a.get("result", a.get("taken")) != b.get("result", b.get("taken")):
            return step, "The compiled rules took different paths." if step["kind"] != "arithmetic" else (
                "The calculation changed the reading."
            )
    if {before["status"], after["status"]} == {"no_comparison", "gap"}:
        events = {}
        for side, name in [(before, "before"), (after, "after")]:
            candidates = [s[name] for s in steps if s[name]]
            if side["status"] == "no_comparison":
                guards = [e for e in candidates if e["kind"] == "branch"]
                events[name] = (guards or candidates)[-1]
            else:
                events[name] = candidates[-1]
        choice: Record = {"kind": "exit", **events}
        steps.append(choice)
        return choice, "One path ended without a comparison. The other needed a missing value."
    if (before["status"] == "not_judged" or after["status"] == "not_judged") and before.get("link"):
        choice = {"kind": "link"}
        for side, name in [(before, "before"), (after, "after")]:
            choice[name] = {"label": f"{side['link']} · {STATUS[side['status']]}", "code": declaration(side, "")}
        steps.insert(0, choice)
        return choice, "The link no longer gives the same job."
    raise SchemaError("The outcomes differ, but no changed decision has a certain source line.")


def _read_change(a: Record, b: Record) -> str:
    prop = a.get("property") or a["op"].replace("_", " ")
    who = f" on {a['id']}" if a.get("id") else ""
    if a["op"] in ("geometry_height", "vertex_height"):
        prop = "height"
    if a["op"] == "area_holds":
        where = "inside" if b["value"] else "outside"
        return f"The tested point is now {where} {a['id']}."
    if a["op"] == "link_at":
        return f"{a['id']}.{prop} now leads to {b['value']} instead of {a['value']}."
    if a["op"] in ("thing_distance", "place_distance", "distance_to_thing", "border_distance"):
        prop = "distance"
    if b.get("known") is False:
        return f"The {prop}{who} is now unknown."
    if a.get("known") is False:
        return f"The {prop}{who} is now known."
    if a.get("value") is not None and b.get("value") is not None:
        old, new = (amount(e["value"], e.get("unit", ""), True) for e in (a, b))
        return f"The {prop}{who} changed from {old} to {new}."
    return f"The {prop}{who} changed."


def _operator(text: str, op: str) -> bool:
    token = {"mul": "*", "add": "+", "sub": "-", "div": "/"}.get(op.split(".")[-1])
    return token is not None and token in text.split("//")[0]
