"""Join the comparison to survey rows without interpreting rule source."""

from __future__ import annotations

from typing import Any

Record = dict[str, Any]


def complete(result: Record, ids: list[str], data: Record | None, schema: Record) -> None:
    """Add row locators, separate a missing id from an empty return and name the missing field."""
    rows: dict[str, tuple[str, int]] = {}
    # An observation on the already selected map has no JSON row ordinals.
    if data is not None:
        for kind in schema["kinds"]:
            name = kind["name"]
            for i, row in enumerate(data.get(name) or [], 1):
                if isinstance(row, dict) and isinstance(row.get("id"), str):
                    rows[row["id"]] = (name, i)
    if data is not None and result["status"] in ("not_judged", "no_comparison"):
        absent = [name for name in ids if name not in rows]
        if absent:
            result.update(status="unknown_id", unknown=absent, occurrences=[])
            return
    for answer in result["occurrences"]:
        for thing in answer["things"]:
            if thing["id"] in rows:
                thing["row"] = rows[thing["id"]][1]
        reads = answer.setdefault("reads", [])
        if result["link"] and len(ids) >= 2 and len(answer.get("ends", [])) == 2:
            reads.insert(0, {"op": "each", "property": result["link"], "id": ids[0], "value": ids[1]})
        answer["reads"] = _distinct(reads)
        for read in answer["reads"]:
            if read["op"] in ("near_thing", "near_thing_if_covered", "line_length", "geometry_length"):
                points: list[Record] = next((t["points"] for t in answer["things"] if t["id"] == read.get("id")), [])
                if read["op"] in ("near_thing", "near_thing_if_covered"):
                    if len(points) == 1:
                        read["at"] = points[0]
                elif len(points) >= 2:
                    read.update(at=points[0], to=points[-1])
            if read["op"] == "rule_also" and read.get("code"):
                for reading in answer.get("readings", []):
                    if reading["name"] == read["property"]:
                        reading["code"] = read["code"]
        if answer["status"] in ("finding", "pass"):
            # The judge probes readings. It never solves for map coordinates or edits to links.
            answer["map_edit"] = None
        if answer.get("readings") and not answer.get("code"):
            answer["source_help"] = (
                "No source line recorded — rerun lox explain with --rule pointing to the Python source "
                "or use make explain with rule=FILE for Rust or TypeScript."
            )
        if "gap" in answer:
            answer["missing"] = _missing(answer, rows)
        for end in answer.get("ends", []):
            _selectors(answer, end)
            for case in end["cases"]:
                limits = case.get("limits", [])
                if case.get("off") or case.get("switch", {}).get("value"):
                    case["result"] = "off"
                elif limits and "result" in limits[0]:
                    case["result"] = next(
                        status
                        for status in ("finding", "gap", "pass")
                        if any(limit["result"] == status for limit in limits)
                    )


def _selectors(answer: Record, end: Record) -> None:
    # Only drop an unknown if varying it never changes even the source
    # of an edge, holding every other selector fixed.
    for selector in list(answer["reads"]):
        if selector["op"] != "selector" or selector["id"] != end["id"] or selector["known"]:
            continue
        name = selector["property"]
        unique: dict[str, Record] = {}
        for case in end["cases"]:
            when = {k: v for k, v in case["when"].items() if k != name}
            key = repr(when)
            if key in unique and unique[key] != dict(case, when=when):
                break
            unique[key] = dict(case, when=when)
        else:
            end["cases"] = list(unique.values())
            answer["reads"].remove(selector)


def _distinct(reads: list[Record]) -> list[Record]:
    # Multiple property probes, or a label at an already recorded place,
    # give the same evidence. Retain the first code location.
    out = []
    seen = set()
    for read in reads:
        key = repr({k: v for k, v in read.items() if k != "code"})
        if key not in seen:
            out.append(read)
            seen.add(key)
    return out


def _missing(answer: Record, rows: dict[str, tuple[str, int]]) -> Record:
    gap = answer["gap"]
    reason, about = gap["reason"], gap["about"]
    if "problem" in answer:
        problem = answer["problem"]
        location = {k: problem.get(k) for k in ("kind", "row", "property")}
        if problem.get("rule") == "schema.height":
            samples = [
                r
                for r in answer["reads"]
                if r["op"] in ("geometry_height", "vertex_height")
                and r.get("id") == about
                and r.get("known") is False
                and r.get("at")
            ]
            if len(samples) == 1:
                location.update(id=about, sample="height", at=samples[0]["at"])
        return location
    missing: Record = answer.get("missing", {})
    if missing:
        if missing["id"] in rows:
            missing["kind"], missing["row"] = rows[missing["id"]]
        return missing
    if reason in ("missing_table", "outside_coverage"):
        missing["table"] = about
    unknown = [r for r in answer["reads"] if r.get("known") is False]
    if reason == "unknown_incoming":
        missing["id"] = about
    elif exact := [r for r in unknown if about in (r.get("id"), r.get("property")) or about in r.get("tables", [])]:
        read = exact[-1]
        missing.update({k: read[k] for k in ("id", "property", "at", "within_mm") if k in read})
        if read["op"] in ("geometry_height", "vertex_height"):
            missing["sample"] = "height"
    elif reason in (
        "missing_link",
        "missing_value",
        "not_in_data",
        "cannot_measure",
        "arithmetic",
        "too_short",
        "horizon",
    ):
        if about in rows:
            missing.update(id=about)
        elif reason in ("missing_link", "missing_value", "not_in_data") and answer["subjects"]:
            missing.update(id=answer["subjects"][0], property=about)
    if missing.get("id") in rows:
        missing["kind"], missing["row"] = rows[missing["id"]]
    return missing
