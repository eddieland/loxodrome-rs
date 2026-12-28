"""Preview one rule's unmarked quantities using paired Loxodrome explanations."""

from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from pathlib import Path
from typing import Any

from inventory import Record, inventory, require


def compare(rule: Record, slots: list[Record], before: Record, after: Record) -> list[Record]:
    """Compare known occurrences in engine order, including repeated keys."""
    key = before["key"]
    escaped = rule["id"].replace("%", "%25").replace("/", "%2F").replace("@", "%40").replace("#", "%23")
    require(isinstance(key, str) and key.startswith(escaped + "/"), "wrong key for rule")
    for report in (before, after):
        require(report["key"] == key and report["rule"] == rule["id"]
                and type(report["version"]) is int and report["version"] == rule["version"],
                "key, rule or version mismatch")
        require(report.get("format", 1) == 1 and not report.get("warning") and report["trial"] is False
                and not any(report.get(k) for k in ("stop", "problem", "gaps", "stopped", "missing_tables")),
                "unsupported explanation, build warning or trial")
        require(report["status"] in ("pass", "finding"), f"{key}: {report['status']} is not a known verdict")
        require(isinstance(report["occurrences"], list) and report["occurrences"]
                and report["status"] == report["occurrences"][0]["status"],
                "missing or inconsistent occurrences")
    for field in ("map", "profile", "build"):
        require(before.get(field) == after.get(field), f"{key}: different {field}")
    rows: list[Record] = []
    require(len(before["occurrences"]) == len(after["occurrences"]), f"{key}: occurrence count changed")
    for ordinal, (old, new) in enumerate(zip(before["occurrences"], after["occurrences"], strict=True), 1):
        label = f"{key} occurrence {ordinal}"
        for field in ("subjects", "at", "shown"):
            require(old.get(field) == new.get(field), f"{label}: different {field}")
        require(isinstance(old["subjects"], list) and old["subjects"], f"{label}: missing subjects")
        left = _known(old, slots, "current", label)
        right = _known(new, slots, "preview", label)
        require(left == right, f"{label}: different active limits or selectors")
        evidence = []
        for slot, a, b in zip(slots, old["readings"], new["readings"], strict=True):
            require(a["unit"] == b["unit"], f"{label}: unit changed")
            if slot["candidate"]:
                # A larger discrepancy cannot be explained by rounding to the named unit.
                require(abs(a["measured"] - b["measured"]) <= 0.5, f"{label}: incompatible readings")
            else:
                require(a["measured"] == b["measured"], f"{label}: fixed reading changed")
            evidence.append(dict(name=slot["name"], unit=b["unit"], before=a["measured"], after=b["measured"]))
        rows.append(dict(key=key, occurrence=ordinal, before=old["status"], after=new["status"],
                         changed=old["status"] != new["status"], readings=evidence, active=left))
    return rows


def _known(item: Record, slots: list[Record], side: str, label: str) -> list[Record]:
    require(item["status"] in ("pass", "finding") and "bound" not in item and "gap" not in item,
            f"{label}: gap, bound or unknown verdict")
    require(len(item["readings"]) == len(slots), f"{label}: incomplete readings")
    show_mode = any(slot[side] == "exact" for slot in slots)
    for slot, reading in zip(slots, item["readings"], strict=True):
        name, unit = slot["name"], reading["unit"]
        require(reading["name"] == name and reading["sense"] == slot["sense"], f"{label}: wrong reading slot")
        require("bound" not in reading, f"{label}: bounded reading")
        if slot[side] == "count":
            require(unit == "", f"{name}: expected a count")
        else:
            require(unit and all(e["name"].endswith("_" + unit.replace("/", "_per_").lower())
                                 for e in slot["edges"]), f"{name}: unit mismatch")
        # The engine omits all comparison labels when no quantity is exact.
        require(reading.get("comparison", None if show_mode else slot[side]) == slot[side],
                f"{label}: unexpected comparison for {name}")
        value = reading["measured"]
        require(type(value) in (int, float) and math.isfinite(value), f"{label}: need a finite known value")
        require(slot[side] == "exact" or type(value) is int, f"{label}: expected a whole reading")

    require(isinstance(item["ends"], list) and item["ends"], f"{label}: missing active limits")
    active = []
    for end in item["ends"]:
        require(len(end["cases"]) == 1, f"{label}: unresolved selector")
        case = end["cases"][0]
        require(isinstance(case["when"], dict) and all(isinstance(v, list) and len(v) == 1
                for v in case["when"].values()), f"{label}: unresolved selector")
        require(not case.get("off") and "switch" not in case, f"{label}: disabled setting")
        edges = []
        for slot, limit in zip(slots, case["limits"], strict=True):
            require(("upper" in limit) == (slot["sense"] == "band"), f"{label}: band mismatch")
            require(limit.get("result", "pass") in ("pass", "finding"), f"{label}: unresolved limit")
            for i, edge in enumerate(slot["edges"]):
                part = limit if i == 0 else limit["upper"]
                name, value = part["name"], part["value"]
                require(name == edge["name"] and type(value) is int, f"{label}: invalid edge")
                if "exception" in part:
                    require(any(x["index"] == part["exception"] and x["value"] == value
                                and x["selector"] == part["where"]
                                for x in edge.get("exceptions", [])), f"{label}: unverified exception")
                else:
                    require(value == edge["effective"] and "where" not in part, f"{label}: different {name}")
                edges.append({k: part[k] for k in ("name", "value", "exception", "where") if k in part})
        active.append(dict(id=end["id"], when=case["when"], edges=edges))
    return active


def _json(text: str) -> Record:
    def unique(pairs: list[tuple[str, Any]]) -> Record:
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON field")
        return obj

    result = json.loads(text, object_pairs_hook=unique)
    require(isinstance(result, dict), "expected a JSON object")
    return result


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _exact_file(original: str, slots: list[Record]) -> str:
    # Insert in memory only. Verify that parsing changed just the intended choices.
    expected = tomllib.loads(original)
    names = [s["name"] for s in slots if s["candidate"]]
    table = expected.setdefault("comparison", {})
    require(isinstance(table, dict), "primary count named comparison prevents a settings override")
    table.update(dict.fromkeys(names, "exact"))
    entries = "".join(f'{json.dumps(n, ensure_ascii=False)} = "exact"\n' for n in names)
    lines = original.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.partition("#")[0].strip() == "[comparison]":
            edited = "".join(lines[:i + 1]) + "\n" + entries + "".join(lines[i + 1:])
            break
    else:
        edited = original + "\n[comparison]\n" + entries
    require(tomllib.loads(edited) == expected, "could not isolate comparison choices")
    return edited


def _live(args: argparse.Namespace, settings: str, profile: str) -> tuple[Record, list[tuple[Record, Record]]]:
    try:
        from loxodrome.rules import core
    except ImportError as error:
        raise ValueError("live preview requires the pinned native loxodrome extension") from error

    module = args.section.read_bytes()
    section = _json(core.rule_section(module))
    require(section["format"] == 3, "need a format 3 rule")
    rule = section["rule"]
    slots = inventory(rule, tomllib.loads(settings), tomllib.loads(profile))
    if not args.key:
        return rule, []
    require(any(s["candidate"] for s in slots), "no unmarked quantity to compare")
    layout, rows = _text(args.schema), _text(args.map)
    candidate = _exact_file(settings, slots)

    def explain(key: str, file: str) -> Record:
        source = {"file": str(args.settings), "text": file}
        files = {"override": source, "rule": source,
                 "profile": {"file": str(args.profile), "text": profile}}
        result = _json(core.explain(layout, rows, key, [module], json.dumps(files), 1))
        require(result["status"] in ("pass", "finding"), f"{key}: {result['status']} {result.get('why', '')}")
        return dict(result, key=key, map=str(args.map), profile=str(args.profile) if args.profile else None)

    return rule, [(explain(k, settings), explain(k, candidate)) for k in args.key]


def main() -> int:
    """Print one complete JSON preview or a diagnostic on stderr."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", type=Path, help="section JSON or compiled .wasm")
    parser.add_argument("settings", type=Path, help="original adjacent TOML")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--pair", type=Path, nargs=2, action="append", metavar=("CURRENT", "PREVIEW"))
    parser.add_argument("--schema", type=Path, help="compiled schema JSON for live keys")
    parser.add_argument("--map", type=Path)
    parser.add_argument("--key", action="append", help="full comparison key, once per key")
    args = parser.parse_args()
    try:
        settings = _text(args.settings)
        profile = _text(args.profile) if args.profile else ""
        if args.key or args.map or args.schema:
            require(args.key and args.map and args.schema and not args.pair and args.section.suffix == ".wasm",
                    "live preview needs .wasm, --schema, --map and --key without --pair")
        if args.section.suffix == ".wasm":
            require(not args.pair, "use a JSON section for offline pairs")
            rule, pairs = _live(args, settings, profile)
        else:
            section = _json(_text(args.section))
            require(section["format"] == 3, "need format 3 section JSON")
            rule = section["rule"]
            pairs = [(_json(_text(a)), _json(_text(b))) for a, b in args.pair or []]
        slots = inventory(rule, tomllib.loads(settings), tomllib.loads(profile))
        names = [s["name"] for s in slots if s["candidate"]]
        require(names or not pairs, "no unmarked quantity to compare")
        if pairs:
            require(all(a.get("map") == pairs[0][0].get("map") and a.get("profile") == pairs[0][0].get("profile")
                        and a.get("build") == pairs[0][0].get("build") for a, _ in pairs),
                    "mixed maps, profiles or builds")
        keys = set()
        results = []
        for before, after in pairs:
            require(before.get("map"), "need a common map identifier")
            require(bool(before.get("profile")) == bool(args.profile), "profile evidence mismatch")
            require(before["key"] not in keys, "give each key once with all its occurrences")
            keys.add(before["key"])
            results.extend(compare(rule, slots, before, after))
        output = dict(rule=rule["id"], version=rule["version"], profile=str(args.profile) if args.profile else None,
                      map=pairs[0][0]["map"] if pairs else None,
                      candidates=names, inventory=slots, scope="selected keys" if pairs else "inventory only",
                      compared=len(results), changed=sum(r["changed"] for r in results) if pairs else None,
                      occurrences=results)
        print(json.dumps(output, allow_nan=False, indent=2, sort_keys=True))
        return 0
    except KeyError as error:
        print(f"Preview refused: missing field {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, IndexError, AttributeError, ImportError, OverflowError) as error:
        print(f"Preview refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
