"""Offline inventory and an illustrative comparison of the bundled synthetic crossings."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tomllib
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from inventory import Record, inventory, require

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def compare(rule: Record, slots: list[Record], before: Record, after: Record, roster: Record) -> list[Record]:
    """Compare supplied labels against an independent roster of invented crossings.

    The roster belongs to the illustration. Native reports cannot supply
    the independent crossing IDs, input bindings or known values used here.
    """
    context = roster["context"]
    require(set(context) == {"illustrative", "trial", "format", "key", "rule", "version", "map", "settings",
                             "profile", "build"}, "incomplete illustration context")
    require(context["illustrative"] is True and context["trial"] is False
            and type(context["format"]) is int and context["format"] == 1,
            "need the illustrative roster")
    require(context["rule"] == rule["id"] and context["version"] == rule["version"], "different rule")
    require(rule.get("link") is None, "linked ends need engine evidence")
    require(not any("exceptions" in e for s in slots for e in s["edges"]),
            "exception selection needs engine evidence")
    require(any(s["candidate"] for s in slots), "no unmarked quantity to compare")
    crossings = roster["crossings"]
    ids = [c["id"] for c in crossings]
    require(ids and all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids),
            "missing or ambiguous crossing identity")
    for report in (before, after):
        require(set(report) == set(context) | {"status", "occurrences"}, "missing or extra report fields")
        _same({k: report[k] for k in context}, context, "different format, build, map, settings or profile")
        items = report["occurrences"]
        require(isinstance(items, list) and [i["id"] for i in items] == ids, "incomplete or reordered crossings")
        require(report["status"] == items[0]["status"], "inconsistent summary")

    rows = []
    for index, crossing in enumerate(crossings):
        old, new = before["occurrences"][index], after["occurrences"][index]
        a = _check(old, crossing, roster, slots, "current")
        b = _check(new, crossing, roster, slots, "preview")
        values = []
        for slot, left, right, first, last in zip(slots, old["readings"], new["readings"], a, b, strict=True):
            require(slot["candidate"] or first == last, "result changed on a fixed limit")
            values.append(dict(name=left["name"], unit=left["unit"], before=left["measured"], after=right["measured"],
                               result_before=first, result_after=last, changed=first != last))
        status_changed = old["status"] != new["status"]
        winner_changed = _winner(old) != _winner(new)
        rows.append(dict(key=context["key"], occurrence=index + 1, id=crossing["id"], code=crossing["code"],
                         before=old["status"], after=new["status"], status_changed=status_changed,
                         finding_before=old["finding"], finding_after=new["finding"], winner_changed=winner_changed,
                         readings=values, changed=status_changed or winner_changed or a != b))
    return rows


def _check(item: Record, crossing: Record, roster: Record, slots: list[Record], side: str) -> list[str]:
    label = f"{crossing['id']} ({side})"
    identity = dict(roster["location"], id=crossing["id"], code=crossing["code"])
    require(set(item) == set(identity) | {"status", "finding", "readings", "ends"},
            f"{label}: incomplete or unsupported occurrence")
    _same({k: item[k] for k in identity}, identity, f"{label}: different identity, source or map objects")
    ends = item["ends"]
    require(isinstance(ends, list) and len(ends) == 1 and set(ends[0]) == {"id", "cases"}
            and ends[0]["id"] == identity["subjects"][0], f"{label}: unsupported judged ends")
    cases = ends[0]["cases"]
    require(isinstance(cases, list) and len(cases) == 1 and set(cases[0]) == {"when", "limits"}
            and cases[0]["when"] == {}, f"{label}: selectors need engine evidence")
    limits = cases[0]["limits"]
    readings = item["readings"]
    require(isinstance(limits, list) and isinstance(readings, list)
            and len(limits) == len(readings) == len(slots), f"{label}: missing limit or reading")
    results = []
    failed = []
    for slot, reading, limit, known in zip(slots, readings, limits, crossing["known"], strict=True):
        name, mode = slot["name"], slot[side]
        require(slot["quantity"] in ("Length", None), f"{name}: unsupported quantity")
        unit = "" if mode == "count" else "mm"
        require(not unit or all(e["name"].endswith("_mm") for e in slot["edges"]), f"{name}: unsupported unit")
        _check_measurement(known, reading["measured"], mode)
        _same(reading, dict(name=name, unit=unit, sense=slot["sense"], comparison=mode, measured=reading["measured"]),
              f"{label}: inconsistent reading for {name}")
        require("result" in limit and limit["result"] in ("pass", "finding"), f"{label}: missing or unknown result")
        result = limit["result"]
        expected = _edge(slot["edges"][0], roster)
        if slot["sense"] == "band":
            expected["upper"] = _edge(slot["edges"][1], roster)
        _same(limit, dict(expected, result=result), f"{label}: different active limit or source for {name}")
        results.append(result)
        if result == "finding":
            failed.append(dict(limit={"name": name}, measured=reading["measured"], unit=unit))

    # Check agreement between supplied labels. Never decide a breach from a threshold.
    require(len(failed) <= 1, f"{label}: cannot establish priority among multiple breaches")
    require(item["status"] == ("finding" if failed else "pass"), f"{label}: contradictory results")
    _same(item["finding"], failed[0] if failed else None, f"{label}: inconsistent winning finding")
    return results


def _winner(item: Record) -> str | None:
    if item["finding"] is None:
        return None
    name: str = item["finding"]["limit"]["name"]
    return name


def _edge(edge: Record, roster: Record) -> Record:
    name = edge["name"]
    source = roster["sources"][name]
    layer = "profile" if "profile" in edge else "rule"
    filename = roster["context"]["profile" if layer == "profile" else "settings"]
    require(source["layer"] == layer and source["file"] == filename
            and type(source["line"]) is int and source["line"] > 0, f"{name}: invalid settings provenance")
    return dict(name=name, value=edge["effective"], source=source)


def _check_measurement(known: object, measured: object, mode: str) -> None:
    # Check the display of the independently supplied decimal fixture value.
    # This only covers literal mm and counts. No unit conversion or verdict.
    require(type(known) in (int, float) and type(measured) in (int, float), "missing numeric evidence")
    number = Decimal(str(known))
    require(number.is_finite(), "unknown reading")
    if mode == "rounded":
        number = number.to_integral_value(rounding=ROUND_HALF_UP)
    require(mode == "exact" or type(measured) is int, "expected a whole reading")
    require(number == Decimal(str(measured)), "incompatible measurement")


def _same(actual: object, expected: object, message: str) -> None:
    # JSON true must not stand in for 1, including in nested provenance.
    encoded = json.dumps(actual, sort_keys=True, allow_nan=False)
    require(encoded == json.dumps(expected, sort_keys=True, allow_nan=False), message)


def _json(text: str) -> Record:
    def unique(pairs: list[tuple[str, Any]]) -> Record:
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON field")
        return obj

    result = json.loads(text, object_pairs_hook=unique)
    require(isinstance(result, dict), "expected a JSON object")
    return result


def _read(path: Path) -> Record:
    require(path.is_file() and not path.is_symlink(), "need regular local fixtures")
    return _json(path.read_text(encoding="utf-8"))


def _preview(section: Path, settings: Path, profile: Path | None, demo: bool) -> Record:
    inputs = [section, settings] + ([profile] if profile else [])
    require(all(p.is_file() and not p.is_symlink() for p in inputs), "need regular local input files")
    raw = [p.read_bytes() for p in inputs]
    if demo:
        roster = _read(FIXTURES / "demo.json")
        require({p.name: hashlib.sha256(b).hexdigest() for p, b in zip(inputs, raw, strict=True)} == roster["inputs"],
                "illustrative section, settings or profile changed")
    data = _json(raw[0].decode())
    require(type(data["format"]) is int and data["format"] == 3, "need format 3 section JSON")
    rule = data["rule"]
    slots = inventory(rule, tomllib.loads(raw[1].decode()), tomllib.loads(raw[2].decode()) if profile else {})
    output: Record = dict(
        rule=rule["id"], version=rule["version"], profile=str(profile) if profile else None,
        candidates=[s["name"] for s in slots if s["candidate"]], inventory=slots, scope="inventory only",
        migration_verified=False, compared=0, changed=None, occurrences=[],
    )
    if demo:
        context = roster["context"]
        require(context["map"] == "demo.json" and context["profile"] == inputs[2].name
                and context["settings"] == settings.name, "different bundled input names")
        rows = compare(rule, slots, _read(FIXTURES / "rounded.json"), _read(FIXTURES / "exact.json"), roster)
        output.update(
            scope="illustrative offline demo only", illustrative=True, context=context, profile=context["profile"],
            location=roster["location"], sources=roster["sources"], occurrences=rows,
            compared=len(rows), changed=sum(r["changed"] for r in rows),
            status_changes=sum(r["status_changed"] for r in rows),
        )
    return output


def main() -> int:
    """Print an inventory or the bundled illustration. Refuse external verdict evidence."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", nargs="?", type=Path, help="format 3 section JSON")
    parser.add_argument("settings", nargs="?", type=Path, help="original adjacent TOML")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--demo", action="store_true", help="show only the included invented crossings")
    args = parser.parse_args()
    try:
        if args.demo:
            require(not (args.section or args.settings or args.profile), "the illustration uses only bundled files")
            result = _preview(FIXTURES / "section.json", FIXTURES / "gate.toml", FIXTURES / "short.toml", True)
        else:
            require(args.section and args.settings and args.section.suffix == ".json", "need section JSON and TOML")
            result = _preview(args.section, args.settings, args.profile, False)
        print(json.dumps(result, allow_nan=False, indent=2, sort_keys=True))
        return 0
    except KeyError as error:
        print(f"Preview refused: missing field {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, IndexError, AttributeError, OverflowError) as error:
        print(f"Preview refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
