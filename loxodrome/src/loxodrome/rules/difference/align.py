"""Follow the selected comparison back to an observed decision."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from decimal import Decimal
from typing import Any

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.explain.text import STATUS, _read, amount, condition

from .counterfactual import decisive
from .effects import Effect
from .sites import declaration, moved_read, verified

Record = dict[str, Any]


def decisions(before: Record, after: Record, effect: Effect, records: list[Record]) -> Record:
    """Pair by operation and subject. Preserve read sites within an unchanged rule."""
    steps = _pair(_events(before), _events(after), same_code=before["sources"] == after["sources"])
    limits = _pair(_limits(before), _limits(after))
    first, reason = _choose(before, after, steps, limits, effect, records)
    # Centre the summary and shared scale on the limit that changed,
    # even when an earlier comparison happened to stay green.
    focus = [x for x in limits if x["before"] and x["after"] and x["before"]["result"] != x["after"]["result"]]
    steps.extend(limits)
    for side, name in [(before, "before"), (after, "after")]:
        event = first[name]
        if not event or not verified(side, event.get("code")):
            raise SchemaError(f"The deciding source line {name} the edit is uncertain.")
        side["summary"] = _summary(side, focus or limits, name)
    if len(steps) > 1000:
        raise SchemaError("Too many decisions for one comparison. Choose a more specific key.")
    return {
        "steps": steps,
        "first": steps.index(first),
        "reason": reason,
        "scale": steps.index(focus[0]) if focus else None,
    }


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
                        upper_setting=verified(side, limit.get("upper", {}).get("source")),
                        raw=_returned(side, r, i),
                        comparison=mode,
                        limit=limit["value"],
                        upper=limit.get("upper", {}).get("value"),
                        bound=bound,
                        result=limit["result"],
                    )
                )
    return events


def _returned(side: Record, reading: Record, index: int) -> Any:
    if index:
        values = [
            e["value"]
            for e in side["occurrence"].get("reads", [])
            if e.get("op") == "rule_also" and e.get("property") == reading["name"]
        ]
        return values[0] if len(values) == 1 else None
    exits = [e for e in side["events"] if e["kind"] == "exit" and e.get("key") == side["key"]]
    return exits[side["index"]].get("value") if side["index"] < len(exits) else None


def _events(side: Record) -> list[Record]:
    answer = side["occurrence"]
    reads = answer.get("reads", [])
    events: list[Record] = []
    calls = side["events"]
    wanted = [e for e in calls if e["kind"] == "exit" and e.get("key") == side["key"]]
    stop = wanted[side["index"]] if len(wanted) > side["index"] else None
    # Only an emission's callback and relevant outer reads contribute to its
    # short view. All other emissions remain in the ordered raw recording.
    for r in reads:
        if not calls or r["op"] in ("selector", "parent", "each"):
            events.append(_reading(side, r))
    previous: tuple[Any, ...] = ()
    # The report condenses equal reads. For the selected callback use
    # the actual visits, including a repeated read on another line.
    start = 0
    if stop and stop["op"] in ("emit", "emit_gap"):
        for index, event in enumerate(calls):
            if event is stop:
                break
            if event["op"] == "emit_begin":
                start = index
    for ordinal, ev in enumerate(calls):
        if stop and ev["call"] != stop["call"]:
            continue
        if ev["kind"] == "exit":
            if ev is stop:
                break
            continue
        if ordinal < start and not any(
            _key(dict(r, kind="read")) == _key(ev) and r.get("code") == ev.get("code") for r in reads
        ):
            continue
        if ev["kind"] == "read":
            previous = _key(ev)
            if ev["op"].startswith("near_"):
                # Distinguish the complete result from the portion the
                # rule actually visited before its early return.
                narrowed = [e for e in reads if e.get("selected") and _key(dict(e, kind="read")) == _key(ev)]
                if len(narrowed) == 1:
                    ev = narrowed[0]
            events.append(dict(_reading(side, ev), ordinal=ordinal))
        elif code := verified(side, ev.get("code")):
            text = side["sources"][code["file"]].split("\n")[code["line"] - 1].strip()
            op, kind = ev["op"], ev["kind"]
            if kind == "arithmetic" and op.startswith("f") and ev.get("result") is not None:
                # LLVM can sink an operation to a use on a different line.
                if code["file"].endswith(".rs") and not ev.get("quantity") and not _operator(text, op):
                    continue
                label = f"{op} · {ev['left']}, {ev['right']} → {ev['result']} (base units)"
            elif kind == "branch" and text.startswith(("if ", "elif ", "if(", "while ", "match ", "let Some(")):
                result = ev.get("index", "taken" if ev.get("taken") else "fallthrough")
                label = f"Wasm {op} · {result}"
            elif kind == "compare" and text.startswith(("if ", "elif ", "while ", "if(")):
                label = f"{op} · {ev['left']}, {ev['right']} → {ev['result']}"
            else:
                continue
            item = dict(ev, label=label, ordinal=ordinal)
            if kind in ("branch", "compare"):
                item["preceding_read"] = previous
            events.append(item)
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


def _pair(left: list[Record], right: list[Record], *, same_code: bool = False) -> list[Record]:
    # Reserve matching endpoints first. A reordered read of the other end
    # of a line is not a changed height. Preserve multiplicity throughout.
    pairs: dict[int, int] = {}
    used: set[int] = set()
    for precise in (True, False):
        queues: dict[tuple[Any, ...], deque[int]] = defaultdict(deque)
        for i, event in enumerate(right):
            if i not in used:
                queues[_identity(event, precise, same_code)].append(i)
        for j, event in enumerate(left):
            if j not in pairs and (candidates := queues[_identity(event, precise, same_code)]):
                pairs[j] = candidates.popleft()
                used.add(pairs[j])
    steps = []
    cursor = 0
    for j, e in enumerate(left):
        if j in pairs:
            for i in range(cursor, pairs[j]):
                if i not in used:
                    steps.append({"kind": right[i]["kind"], "before": None, "after": right[i]})
            cursor = max(cursor, pairs[j] + 1)
        steps.append({"kind": e["kind"], "before": e, "after": right[pairs[j]] if j in pairs else None})
    steps.extend({"kind": e["kind"], "before": None, "after": e} for e in right[cursor:])
    return steps


def _identity(event: Record, precise: bool, same_code: bool) -> tuple[Any, ...]:
    key = _key(event)
    if same_code and event["kind"] == "read":
        code = event.get("code") or {}
        key = (*key, code.get("file"), code.get("line"))
    if event["kind"] in ("branch", "compare"):
        return (*key, event.get("preceding_read"))
    if precise and event["kind"] == "arithmetic":
        return (*key, event.get("left"), event.get("right"), event.get("result"))
    if precise and event["kind"] == "read":
        place = [event.get(k) for k in ("at", "to", "from", "station")]
        return (*key, json.dumps(place, sort_keys=True))
    return key


def _gap(gap: Record) -> str:
    why = (gap.get("cause") or gap["reason"]).split("/")[0].removeprefix("schema.").replace("_", " ")
    return f"No verdict · {why} · {gap['about']}"


def _summary(side: Record, limits: list[Record], name: str) -> str:
    answer = side["occurrence"]
    if gap := answer.get("gap"):
        missing = answer.get("missing", {})
        prop = missing.get("property")
        return _gap(gap) + (f" · {prop}" if prop and prop != gap["about"] else "")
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
    return STATUS[side["status"]].rstrip(".") + "."


def _choose(
    before: Record,
    after: Record,
    steps: list[Record],
    limits: list[Record],
    effect: Effect,
    records: list[Record],
) -> tuple[Record, str]:
    changed = [s for s in limits if s["before"] and s["after"] and s["before"]["result"] != s["after"]["result"]]
    # A link can apply one and the same setting to both ends.
    comparisons = {
        json.dumps(
            [{k: v for k, v in e.items() if k not in ("label", "id")} for e in (s["before"], s["after"])],
            sort_keys=True,
        )
        for s in changed
    }
    if len(comparisons) > 1:
        raise SchemaError("More than one limit changed the outcome.")
    for step in limits:
        a, b = step["before"], step["after"]
        if not a or not b or a["result"] == b["result"]:
            continue
        sense = a["sense"] != b["sense"]
        precision = a["comparison"] != b["comparison"]
        edge = a["limit"] != b["limit"] or a["upper"] != b["upper"]
        if a["unit"] != b["unit"] or a["when"] != b["when"]:
            raise SchemaError("The changed limit has different units or selector cases.")
        if sense or precision:
            if edge or (sense and precision) or a["raw"] is None or a["raw"] != b["raw"]:
                raise SchemaError("Several comparison settings changed at once.")
            for side, event in ((before, a), (after, b)):
                event["code"] = declaration(side, event["name"], exact=precision)
            if precision:
                return step, f"{a['name']} switched from {a['comparison']} to {b['comparison']}."
            old = condition(a, {"value": a["limit"]})
            new = condition(b, {"value": b["limit"]})
            return step, f"The passing condition changed from {old} to {new}."
        if edge:
            high = a["upper"] != b["upper"]
            if a["measured"] != b["measured"] or (high and a["limit"] != b["limit"]):
                raise SchemaError("The reading and its limit or both band edges changed together.")
            for event in (a, b):
                event["code"] = event["upper_setting" if high else "setting"]
            old, new = (amount(e["upper" if high else "limit"], e["unit"]) for e in (a, b))
            return step, f"The reading stayed the same. The limit changed from {old} to {new}."
    # A blocked read that ended the job is stronger evidence than some
    # other value that happened to change earlier on the same drawing.
    for name in ("before", "after"):
        side = before if name == "before" else after
        if side["status"] != "gap":
            continue
        gap = side["occurrence"].get("gap", {})
        site = side["occurrence"].get("code") or {}
        blocked = [
            step
            for step in steps
            if step["kind"] == "read"
            and step["before"]
            and step["after"]
            and step[name].get("known") is False
            and step[name].get("code") == {k: site.get(k) for k in ("file", "line")}
            and step["before"].get("known") != step["after"].get("known")
        ]
        if site and len(blocked) == 1 and records[0]["build"]["plain"] == records[1]["build"]["plain"]:
            step = blocked[0]
            entry = step[name]
            if (gap.get("cause") or "").startswith("schema.missing_target/"):
                which = "now" if name == "after" else "previously"
                return step, f"{entry['id']}.{entry['property']} {which} points to missing {gap['about']}."
            return step, _read_change(step["before"], step["after"])
    proof = decisive(records, [before, after], steps, effect)
    if proof:
        step, together = proof
        a, b = step["before"], step["after"]
        if a["op"] == "rule_input":
            a["code"], b["code"] = a.get("source"), b.get("source")
        reason = "The calculation changed." if step["kind"] == "arithmetic" else _read_change(a, b)
        if together:
            numbers = ", ".join(str(i + 1) for i in together)
            reason += f" Replaying steps {numbers} together reversed both verdicts."
            step["together"] = together
        elif step["kind"] == "arithmetic":
            reason = "Exchanging this calculation reversed the verdict in both runs."
        return step, reason
    if {before["status"], after["status"]} == {"no_comparison", "gap"}:
        # Align the guard with the read which ran in its place. Both
        # must be unique in the unmatched part of the executed path.
        choice: Record = {"kind": "branch"}
        indices = []
        for side, name in [(before, "before"), (after, "after")]:
            other = "after" if name == "before" else "before"
            candidates = [(i, s[name]) for i, s in enumerate(steps) if s[name] and not s[other]]
            if side["status"] == "no_comparison":
                candidates = [(i, e) for i, e in candidates if e["kind"] == "branch"]
            else:
                candidates = [(i, e) for i, e in candidates if e["kind"] == "read" and e.get("known") is False]
            # A single null guard can compile to several Wasm tests.
            # Use its final transfer only when all have the same location.
            if not candidates or any(e.get("code") != candidates[-1][1].get("code") for _, e in candidates):
                raise SchemaError("The skipped guard or missing read could not be placed uniquely.")
            index, event = candidates[-1]
            indices.append(index)
            choice[name] = event
        if not moved_read(before, after, choice):
            raise SchemaError("Cannot isolate a single move across the guard.")
        for index in sorted(indices, reverse=True):
            steps.pop(index)
        steps.insert(min(indices), choice)
        return choice, "One path stopped at the guard. The other reached a missing value first."
    if (
        (before["status"] == "not_judged" or after["status"] == "not_judged")
        and effect.field
        and before.get("link") == effect.field[1]
    ):
        choice = {"kind": "link"}
        for side, name in [(before, "before"), (after, "after")]:
            choice[name] = {"label": f"{side['link']} · {STATUS[side['status']]}", "code": declaration(side, "")}
        steps.insert(0, choice)
        return choice, "The link no longer gives the same job."
    raise SchemaError("The outcomes differ, but no changed decision has a certain source line.")


def _read_change(a: Record, b: Record) -> str:
    prop = a.get("property") or a["op"].replace("_", " ")
    who = f" on {a['id']}" if a.get("id") else ""
    if a["op"].startswith("near_") and isinstance(a.get("value"), list) and isinstance(b.get("value"), list):
        names = [", ".join(e["value"]) or "no matches" for e in (a, b)]
        return f"The search{who} changed from {names[0]} to {names[1]}."
    if a["op"] in ("geometry_height", "vertex_height"):
        prop = "height"
    if a["op"] in ("line_length", "geometry_length"):
        prop = "length"
    if a["op"] == "knows_height":
        return f"The height{who} is now " + ("known." if b.get("value") else "unknown.")
    if a["op"] == "area_holds":
        where = "inside" if b["value"] else "outside"
        return f"The tested point is now {where} {a['id']}."
    if a["op"] == "link_at":
        return f"{a['id']}.{prop} now leads to {b['value']} instead of {a['value']}."
    if a["op"] in ("thing_distance", "place_distance", "distance_to_thing", "border_distance"):
        prop = "distance"
        if a.get("other"):
            who += f" to {a['other']}"
    if b.get("known") is False:
        return f"The {prop}{who} is now unknown."
    if a.get("known") is False:
        return f"The {prop}{who} is now known."
    if a.get("known") and b.get("known") and b.get("value") is None:
        return f"{a['id']}.{prop} is now explicitly null."
    if a.get("value") is not None and b.get("value") is not None:
        old, new = (amount(e["value"], e.get("unit", ""), True) for e in (a, b))
        return f"The {prop}{who} changed from {old} to {new}."
    return f"The {prop}{who} changed."


def _operator(text: str, op: str) -> bool:
    token = {"mul": "*", "add": "+", "sub": "-", "div": "/"}.get(op.split(".")[-1])
    return token is not None and token in text.split("//")[0]
