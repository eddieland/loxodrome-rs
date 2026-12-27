"""Run from the repository root. Keep the survey, cache and reports separate."""

from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from loxodrome.rules.load import Use

from example.judge import judge
from example.nightly.source import Register, Row, answers, chutes, inspections, pits

PARK = Path("example/nightly")


def night(source: Path, folder: Path, now: int, ask: Register = inspections, budget: int = 3) -> Path:
    """Judge one survey at a given Unix second. Schedule one writer per folder."""
    park = Use(PARK)
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        (taken,) = db.execute("SELECT taken_utc FROM export").fetchone()
        rows = {"crs": "OGC:CRS84", "units": {"pit": {"depth": "mm"}}, "pit": pits(db), "chute": chutes(db)}

    first = Use(PARK, only=park.rule("pit.depth").file)
    plan = judge(first, rows, record_passes=True)
    wanted = [f["subjects"][0] for f in plan["findings"] if f["rule"] == "pit.depth"]
    folder.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(folder / "cache.sqlite")) as cache, cache:
        rows.update(answers(cache, wanted, now, ask, budget))

    last = max(folder.glob("run-*.json"), default=None)
    previous = json.loads(last.read_text()) if last else None
    run = {
        "as_of_s": now,
        "data_utc": taken,
        "versions": versions(park),
        "rows": rows,
        "plan": plan,
        "report": judge(park, rows, record_passes=True),
        "previous": last.name if last else None,
    }
    run["changes"] = compare(previous, run)
    path = folder / f"run-{time.time_ns()}.json"
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(run, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pending.replace(path)
    return path


def versions(park: Use) -> Row:
    """Keep the actual settings alongside the versions, including rules that said nothing."""
    return {
        "schema": park.schema.version,
        "layout": sha256(park.schema.layout.encode()).hexdigest(),
        "rules": {
            one.rule.id: {
                "version": one.rule.version,
                "source": sha256(one.file.read_bytes()).hexdigest(),
                "settings": one.settings,
                "settings_sha256": sha256(one.settings.encode()).hexdigest(),
            }
            for one in park.rules
        },
    }


def compare(previous: Row | None, current: Row) -> dict[str, list[str]]:
    """Compare keyed answers. A disappearance alone proves nothing."""
    before = _by_key(previous) if previous else {}
    after = _by_key(current)
    common = before.keys() & after.keys()
    gone = sorted(before.keys() - after.keys())
    passed = Counter(current["report"].get("passed", []))
    fixed = []
    for key in gone:
        if previous is None or passed[key] != len(before[key]):
            continue
        if any(status != "findings" for status, _ in before[key]):
            continue
        old, new = previous["versions"], current["versions"]
        rule = before[key][0][1]["rule"]
        if old["layout"] == new["layout"] and rule in old["rules"] and old["rules"][rule] == new["rules"].get(rule):
            fixed.append(key)
    return {
        "new": sorted(after.keys() - before.keys()),
        "still": sorted(k for k in common if before[k] == after[k]),
        "changed": sorted(k for k in common if before[k] != after[k]),
        "gone": gone,
        "fixed": fixed,
    }


def _by_key(run: Row) -> dict[str, list[tuple[str, Row]]]:
    report = run["report"]
    # A deferred search and a timeout both give cannot_measure.
    states = {row["id"]: row["state"] for row in run["rows"]["search"]}
    # A repeated link can give several answers with the same key.
    groups: dict[str, list[tuple[str, Row]]] = defaultdict(list)
    for problem in report["problems"]:
        groups[problem["key"]].append(("problem", problem))
    for prefix, part in [("", report), ("trial ", report["tried"])]:
        for status in ("findings", "gaps"):
            for item in part[status]:
                if item["rule"] == "search.recent":
                    item = dict(item, state=states[item["subjects"][0]])
                groups[item["key"]].append((prefix + status, item))
    return {key: sorted(items, key=lambda item: json.dumps(item, sort_keys=True)) for key, items in groups.items()}
