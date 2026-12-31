"""Count the entire run before choosing rows and looking up their drawings."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from loxodrome.rules.explain import _parts

Record = dict[str, Any]
KEEP = 1500
VERTICES = 300_000
_DRAWINGS = {"point", "line", "line_z", "line_maybe_z", "polygon"}
_LIVE = {"schema.height", "schema.required", "schema.invalid_unit", "schema.missing_target"}


def snapshot(
    run: Record, schema: Record, rows: Record, rules: Record, ordinals: dict[str, int] | None = None
) -> Record:
    """Collect portable evidence without copying private attributes or rule code."""
    main = _select(run)
    trial = _select(run["tried"])
    wanted = _subjects(main, trial)
    rejected = {(f["kind"], f["row"]) for f in main["findings"] if f.get("rejected")}
    left, skipped, nearby = _routes(main, trial, VERTICES)
    things, context, omitted = _drawings(schema, rows, wanted, rejected, ordinals, left, nearby)
    omitted += skipped
    # In particular a fatal problem can repeat the entire rejected input in "found".
    problems = [{k: p[k] for k in ("key", "fatal", "text")} for p in run.get("problems", [])]
    return {
        "run": {**run, **main, "tried": trial, "problems": problems},
        "schema": {k: schema[k] for k in ("name", "version", "digest")},
        "about": {k["name"]: k["about"] for k in schema["kinds"]},
        "fields": {k["name"]: {p["name"]: p["about"] for p in _fields(schema, k)} for k in schema["kinds"]},
        "rules": rules,
        "things": things,
        "context": context,
        "omittedDrawings": omitted,
        "bound": KEEP,
    }


def sample(data: Record, places: int, *, drawings: bool = True) -> Record:
    """Shorten the lists of an existing snapshot, preserving its full counts."""
    run = data["run"]
    main = _select(run, places)
    trial = _select(run["tried"], places)
    wanted = _subjects(main, trial)
    things = {}
    omitted = data["omittedDrawings"] + len(data["context"])
    if not drawings:
        omitted += _routes(main, trial, 0)[1]
    for key, thing in data["things"].items():
        if key in wanted:
            things[key] = thing if drawings else {"kind": thing["kind"], "row": thing["row"]}
        if "points" in thing and (not drawings or key not in wanted):
            omitted += 1
    return dict(data, run={**run, **main, "tried": trial}, things=things, context=[], omittedDrawings=omitted)


def _subjects(main: Record, trial: Record) -> set[str]:
    wanted: set[str] = set()
    for part in (main, trial):
        for f in part["findings"] + part["gaps"] + part.get("skipped", []):
            wanted.update(f["subjects"])
        for key in part.get("passed", []):
            wanted.update(_parts(key)[1])
    return wanted


def _share(groups: dict[str, list[int]], budget: int) -> Iterator[int]:
    # Round-robin stops at short groups. Retain original order and repeats.
    for n, group in enumerate(sorted(groups.values(), key=len)):
        take = min(len(group), budget // (len(groups) - n))
        yield from group[:take]
        budget -= take


def _select(run: Record, places: int | None = None) -> Record:
    part: Record = {"counts": {}, "omitted": 0, "not_in_data": run["not_in_data"]}
    if "not_in_data_code" in run:
        part["not_in_data_code"] = run["not_in_data_code"]
    for name in ("findings", "gaps", "stopped", "passed", "skipped"):
        if name not in run:
            continue
        source = run[name]
        groups: dict[str, list[int]] = defaultdict(list)
        counts: dict[str, Counter[str]] = defaultdict(Counter)
        priority: dict[str, list[int]] = defaultdict(list)
        for i, item in enumerate(source):
            if name == "passed":
                rule, level = unquote(item.split("/", 1)[0]), "passed"
            else:
                rule, level = item.get("rule") or "", item.get("severity", name)
            if places is None:
                counts[rule][level] += 1
            if name == "stopped" or level == "error" or (name == "findings" and item.get("row")):
                priority[rule].append(i)
            else:
                groups[rule].append(i)
        if places is None:
            keep = [i for group in priority.values() for i in group]
            keep.extend(_share(groups, max(KEEP, len(groups))))
        else:
            # Reserve a place per rule while possible. Share the rest among
            # errors and schema findings before other levels.
            reserve = len(groups) if places >= len(groups) + len(priority) else 0
            keep = list(_share(priority, places - reserve))
            keep.extend(_share(groups, places - len(keep)))
        selected = []
        for i in sorted(keep):
            item = source[i]
            if places is not None:
                selected.append(item)
                continue
            if name == "findings" and item.get("row"):
                item = dict(item, limit=None, rejected=item["rule"] not in _LIVE)
            elif name == "stopped" and item.get("file"):
                item = {
                    "rule": item.get("rule"),
                    **({"code": item["code"]} if "code" in item else {}),
                    "file": Path(item["file"]).name,
                    "why": item["why"].removeprefix(item["file"] + ": "),
                }
            selected.append(item)
        if name == "passed" and "pass_readings" in run:
            # The keys can repeat. Keep only the matching occurrences in the sample.
            remaining = Counter(selected)
            readings = []
            for row in run["pass_readings"]:
                if remaining[row["key"]] > 0:
                    readings.append(row)
                    remaining[row["key"]] -= 1
            part["pass_readings"] = readings
        part[name] = selected
        part["counts"][name] = counts
        part["omitted"] += len(source) - len(selected)
    if places is not None:
        part["counts"] = run["counts"]
        part["omitted"] += run["omitted"]
    return part


def _fields(schema: Record, kind: Record) -> Iterator[Record]:
    for owner in schema["kinds"]:
        if owner["name"] == kind["name"] or owner["name"] in kind["is"]:
            yield from owner["properties"]


def _cell(point: list[int]) -> tuple[int, int, int]:
    """A small neighbourhood in three dimensions works across the date line and at a pole."""
    lon, lat = (math.radians(v / 1e9) for v in point)
    r = 63710 * math.cos(lat)
    return round(r * math.cos(lon)), round(r * math.sin(lon)), round(63710 * math.sin(lat))


def _routes(main: Record, trial: Record, left: int) -> tuple[int, int, set[tuple[int, int, int]]]:
    """Keep complete paths within the drawing allowance, without changing the original report."""
    nearby: set[tuple[int, int, int]] = set()
    omitted = 0
    for rows in (main["findings"], trial["findings"], main["gaps"], trial["gaps"]):
        for i, row in enumerate(rows):
            if not (route := row.get("constructed")):
                continue
            if len(route) > left:
                rows[i] = {k: v for k, v in row.items() if k != "constructed"}
                omitted += 1
            else:
                nearby.update(_cell([p["lon_ndeg"], p["lat_ndeg"]]) for p in route)
                left -= len(route)
    return left, omitted, nearby


def _drawings(
    schema: Record,
    rows: Record,
    wanted: set[str],
    rejected: set[tuple[str, int]],
    ordinals: dict[str, int] | None,
    left: int,
    nearby: set[tuple[int, int, int]],
) -> tuple[Record, list[Record], int]:
    things: Record = {}
    context: list[Record] = []
    omitted = 0
    for subjects in (True, False):
        for kind in schema["kinds"]:
            name = kind["name"]
            column = next((p for p in _fields(schema, kind) if not p["link"] and p["type"] in _DRAWINGS), None)
            for i, row in enumerate(rows.get(name, []), 1):
                if (
                    not isinstance(row, dict)
                    or (ordinals is None and (name, i) in rejected)
                    or not isinstance(row.get("id"), str)
                ):
                    continue
                key = row["id"]
                if (key in wanted) != subjects:
                    continue
                if subjects:
                    things[key] = {"kind": name, "row": ordinals.get(key, i) if ordinals else i}
                if not column or not (raw := row.get(column["name"])):
                    continue
                shape = column["type"]
                points = [raw] if shape == "point" else raw["shell"] if shape == "polygon" else raw
                if len(points) > left:
                    omitted += int(subjects)
                    continue
                plan = [p[:2] for p in points]
                drawing = {"shape": shape, "points": plan}
                if subjects:
                    things[key].update(drawing)
                    nearby.update(map(_cell, plan))
                elif any(_cell(p) in nearby for p in plan):
                    # Surroundings carry neither a name nor any other columns.
                    context.append(drawing)
                    if len(context) >= 500:
                        return things, context, omitted
                else:
                    continue
                left -= len(points)
    return things, context, omitted
