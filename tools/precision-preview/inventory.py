"""Identify comparison choices in a rule section and its original settings."""

from __future__ import annotations

from typing import Any

Record = dict[str, Any]


def require(ok: object, reason: str) -> None:
    """Refuse an unsupported preview before printing any results."""
    if not ok:
        raise ValueError(reason)


def inventory(rule: Record, settings: Record, profile: Record) -> list[Record]:
    """List reading slots once, retaining both edges and profile provenance."""
    require(isinstance(rule["id"], str) and rule["id"] and type(rule["version"]) is int, "invalid id or version")
    require(isinstance(rule["numbers"], list), "need declared numbers")
    primary = rule["limit"]
    first = primary["name"]
    require(set(profile) <= {rule["id"]}, "supply only this rule's profile table, no shared overrides")
    local = profile.get(rule["id"], {})
    if profile:
        require(local.get("version") == rule["version"] and type(local["version"]) is int, "stale profile version")
        require(isinstance(local.get("why"), str) and local["why"].strip(), "profile needs why")
    choices = {} if first == "comparison" else settings.get("comparison", {})
    saved = rule.get("comparison", {})
    require(isinstance(choices, dict) and isinstance(saved, dict), "expected a comparison table")
    numbers = settings.get("numbers", {})
    require(isinstance(numbers, dict), "expected [numbers]")
    declarations = [primary, *rule["numbers"]]
    names = [d["name"] for d in declarations] + [d["upper"] for d in declarations if d.get("upper")]
    require(len(set(names)) == len(names) and all(isinstance(n, str) and n for n in names), "bad or repeated name")
    require(set(numbers) == set(names) - {first}, "supply every additional number and upper end exactly once")
    require(set(settings) <= {first, "comparison", "numbers", "range", "why", "severity", "except", "when", "trial"},
            "unknown rule setting")
    require(settings.get("trial", False) is False and not rule.get("trial"), "trial rules unsupported")
    require(settings.get("when", "instant") in ("instant", "debounced", "on demand", "batch"), "unsupported when")
    require(settings.get("severity") in ("info", "warning", "error"), "missing or invalid severity")
    require(rule.get("horizon") is None, "horizon needs engine review")
    inputs = {d["name"] for d in declarations if d["stricter"] == 0}
    slots = set(names) - inputs
    allowed = {d["name"] for d in declarations} - inputs
    require(first in allowed and (set(choices) | set(saved)) <= allowed, "unknown, input or upper comparison")
    require(set(local) <= slots | {"version", "why", "except"}, "unsupported profile choice or input change")

    require(not rule.get("exceptions"), "use unfilled declarations for exception inventory")
    filled = "value" in primary
    ends = rule.get("ends", [])
    require(isinstance(ends, list) and (filled or "ends" not in rule), "unexpected upper declarations")
    bands = [d for d in declarations if d.get("upper") is not None]
    require(not filled or len(ends) == len(bands), "missing or extra upper declaration")
    if filled:
        for band, end in zip(bands, ends, strict=True):
            _check_upper(band, end, numbers)
    exceptions = _exceptions(settings, local, slots)

    def edge(name: str) -> Record:
        entry = settings if name == first else numbers[name]
        require(isinstance(entry, dict), f"{name}: shared values unsupported")
        if name != first:
            require(set(entry) <= {"value", "why", "range"}, f"{name}: unexpected setting")
        value = entry[name if name == first else "value"]
        require(type(value) is int, f"{name}: need a whole literal, no shared values")
        require(isinstance(entry.get("why"), str) and entry["why"].strip(), f"{name}: missing why")
        result: Record = {"name": name, "default": value, "effective": local.get(name, value)}
        span = entry.get("range")
        if span is not None:
            require(isinstance(span, list) and len(span) == 2 and all(type(v) is int for v in span)
                    and span[0] < span[1] and span[0] <= value <= span[1], f"{name}: invalid range")
        if name in local:
            _override(name, local[name], span)
            result["profile"] = local[name]
        if name in exceptions:
            for exc in exceptions[name]:
                if exc["source"] == "profile" or span is not None:
                    _override(name, exc["value"], span)
            result["exceptions"] = exceptions[name]
        return result

    rows: list[Record] = []
    for index, d in enumerate(declarations):
        name, direction = d["name"], d["stricter"]
        require(type(direction) is int and direction in (-1, 0, 1), f"{name}: invalid stricter")
        require(type(d.get("break_at", False)) is bool, f"{name}: invalid break_at")
        if name in inputs:
            require("exact" not in d and not d.get("upper") and not d.get("break_at"), f"{name}: invalid input")
            edge(name)
            continue
        require("of" in d or "value" in d, f"{name}: need quantity or explicit null for a count")
        quantity = d.get("of")
        if not index and "value" in d:
            value = d["value"]
            require(isinstance(value, dict) or type(value) is int, "invalid filled primary")
            quantity = value["of"] if isinstance(value, dict) else None
            require(d.get("of", quantity) == quantity, f"{name}: inconsistent quantity")
        require(quantity is None or isinstance(quantity, str) and quantity, f"{name}: invalid quantity")
        for table in (saved, choices):
            require(table.get(name, "rounded") in ("exact", "rounded"), f"{name}: invalid comparison")
        source = "unmarked"
        mode = "rounded"
        if name in saved:
            source, mode = "section", saved[name]
        if name in choices:
            source, mode = "settings", choices[name]
        if "exact" in d:
            require(type(d["exact"]) is bool, f"{name}: expected boolean exact")
            fixed = "exact" if d["exact"] else "rounded"
            require(source == "unmarked" or mode == fixed, f"{name}: conflicting comparisons")
            source, mode = "code", fixed
        candidate = quantity is not None and source == "unmarked"
        if quantity is None:
            mode = "count"
        sense = {1: ("at_most", "below"), -1: ("at_least", "above")}[direction][d.get("break_at", False)]
        edges = [edge(name)]
        if d.get("upper") is not None:
            require(direction == 1 and not d.get("break_at"), f"{name}: invalid band")
            sense = "band"
            edges.append(edge(d["upper"]))
            # Without the schema, avoid guessing which selectors can overlap.
            low, high = edges
            for field in ("default", "effective"):
                largest = max(_values(low, field))
                smallest = min(_values(high, field))
                require(smallest - largest >= (1 if mode == "exact" else 2),
                        f"{name}: empty band or selector overlap needs engine review")
        rows.append(dict(name=name, role="secondary" if index else "primary", sense=sense, quantity=quantity,
                         source=source, current=mode, preview="exact" if candidate else mode,
                         candidate=candidate, edges=edges))
    return rows


def _values(edge: Record, field: str) -> list[int]:
    values = [edge[field]]
    for exc in edge.get("exceptions", []):
        if field == "effective" or exc["source"] == "settings":
            values.append(exc["value"])
    return values


def _check_upper(band: Record, end: Record, numbers: Record) -> None:
    name = band["upper"]
    require(set(end) <= {"name", "of", "value", "stricter", "upper", "shared", "break_at", "why", "range"},
            f"{name}: unsupported upper metadata")
    require(end.get("name") == name and type(end.get("stricter")) is int and end["stricter"] == -1
            and end.get("upper") is None and "exact" not in end and end.get("break_at", False) is False
            and end.get("shared") is None, f"{name}: invalid upper declaration")
    require(isinstance(numbers[name], dict) and type(end.get("value")) is int
            and end["value"] == numbers[name]["value"], f"{name}: inconsistent upper value")
    value = band.get("value")
    quantity = value["of"] if isinstance(value, dict) else band.get("of")
    require("of" in end and end["of"] == quantity, f"{name}: inconsistent upper quantity")
    if quantity is not None:
        # Only a filled primary carries a resolved unit. Additional bands
        # need the schema to rule out ambiguous suffixes.
        require(isinstance(value, dict) and isinstance(value.get("unit"), str) and value["unit"],
                f"{name}: unresolved upper unit, use an unfilled declaration")
        suffix = "_" + value["unit"].lower().replace("/", "_per_")
        require(name.endswith(suffix) and band["name"].endswith(suffix), f"{name}: inconsistent upper unit")


def _override(name: str, value: object, span: Any) -> None:
    require(type(value) is int and span and span[0] <= value <= span[1], f"{name}: outside permitted range")


def _exceptions(settings: Record, local: Record, slots: set[str]) -> dict[str, list[Record]]:
    # The engine numbers expanded selectors across the two layers, starting at one.
    out: dict[str, list[Record]] = {}
    index = 0
    for source, layer in (("settings", settings), ("profile", local)):
        entries = layer.get("except", [])
        require(isinstance(entries, list), f"{source}: expected a list of exceptions")
        seen: list[Record] = []
        for exc in entries:
            require(set(exc) <= slots | {"where", "any", "why"} and ("where" in exc) != ("any" in exc)
                    and set(exc) & slots, f"{source}: unsupported exception")
            places = exc.get("any", [exc.get("where")])
            require(isinstance(places, list) and places, "expected places for exception")
            for place in places:
                require(isinstance(place, dict) and place and place not in seen
                        and all(type(v) in (str, bool) for v in place.values()), "bad or repeated selector")
                seen.append(place)
                index += 1
                for name in set(exc) & slots:
                    require(type(exc[name]) is int, f"{name}: need a whole exception value")
                    out.setdefault(name, []).append(dict(source=source, index=index, value=exc[name], selector=place))
    return out
