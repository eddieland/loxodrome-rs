"""The park's survey export and its inspection register, both invented."""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable
from itertools import groupby
from pathlib import Path
from typing import Any

Row = dict[str, Any]
Register = Callable[[str], list[tuple[str, int]]]


def seed(path: Path) -> None:
    """Make a small survey once. Never replace a survey on a later night."""
    db = sqlite3.connect(path)
    try:
        db.executescript("""
            CREATE TABLE export(taken_utc TEXT);
            INSERT INTO export VALUES ('2026-06-01T15:00:00Z');
            CREATE TABLE landing(
                tag TEXT PRIMARY KEY, area TEXT, east_udeg INTEGER, north_udeg INTEGER,
                surface TEXT, sand_cm INTEGER
            );
            INSERT INTO landing VALUES
                ('A','west',5123000,52340000,'sand',25),
                ('B','west',5123100,52340000,'sand',30),
                ('C','east',5123200,52340000,'mat',NULL),
                ('D','east',5123300,52340000,'sand',NULL),
                ('E','east',5123400,52340000,'sand',26),
                ('F','east',5123500,52340000,'sand',27),
                ('G','east',5123600,52340000,'sand',28);
            CREATE TABLE track(
                slide TEXT, seq INTEGER, east_udeg INTEGER, north_udeg INTEGER, landing_tag TEXT,
                PRIMARY KEY(slide, seq)
            );
            INSERT INTO track VALUES
                ('A',3,5123010,52340000,'A'),
                ('A',1,5123050,52340000,'A'),
                ('A',2,5123030,52340001,'A');
        """)
    finally:
        db.close()


def pits(db: sqlite3.Connection, area: str | None = None) -> list[Row]:
    """A mat has no sand. A missing measurement on sand stays unknown."""
    result = []
    query = "SELECT tag, area, east_udeg, north_udeg, surface, sand_cm FROM landing ORDER BY tag"
    for tag, zone, x, y, surface, cm in db.execute(query):
        if area is not None and zone != area:
            continue
        row: Row = {"id": f"P{tag}", "geometry": [x * 1000, y * 1000]}
        if surface == "mat":
            row["depth"] = None
        elif cm is not None:
            row["depth"] = cm * 10
        result.append(row)
    return result


def west(db: sqlite3.Connection) -> Row:
    """The survey boundary comes from the park, independently of the returned pits."""
    shell = [
        [5_122_950_000, 52_339_950_000],
        [5_123_150_000, 52_339_950_000],
        [5_123_150_000, 52_340_050_000],
        [5_122_950_000, 52_340_050_000],
    ]
    return {"crs": "OGC:CRS84", "covers": {"shell": shell}, "units": {"pit": {"depth": "mm"}}, "pit": pits(db, "west")}


def chutes(db: sqlite3.Connection) -> list[Row]:
    """Read each track in drawing order, including both ends."""
    points = db.execute("SELECT slide, landing_tag, east_udeg, north_udeg FROM track ORDER BY slide, seq")
    rows = []
    for slide, group in groupby(points, lambda p: p[0]):
        track = list(group)
        (tag,) = {point[1] for point in track}
        line = [[x * 1000, y * 1000] for _, _, x, y in track]
        rows.append({"id": f"C{slide}", "into": f"P{tag}", "geometry": line})
    return rows


def inspections(pit: str) -> list[tuple[str, int]]:
    """Stand in for one slow request. Return every visit id and its Unix second."""
    time.sleep(0.05)
    if pit == "PF":
        raise TimeoutError("inspection register unavailable")
    return [("old", 1700000000), ("new", 1780268400)] if pit == "PA" else []


def answers(cache: sqlite3.Connection, wanted: list[str], now: int, ask: Register, budget: int) -> dict[str, list[Row]]:
    """Save one Search per question and one Visit per match, even on a cache hit."""
    cache.execute("CREATE TABLE IF NOT EXISTS replies(question TEXT PRIMARY KEY, asked_s INTEGER, hits TEXT)")
    searches: list[Row] = []
    visits: list[Row] = []
    for pit in sorted(set(wanted)):
        key = f"all-inspections/v1/{pit}"
        row: Row = {"id": key, "pit": pit, "as_of_s": now, "state": "unasked"}
        searches.append(row)
        hit = cache.execute("SELECT asked_s, hits FROM replies WHERE question = ?", (key,)).fetchone()
        if hit and 0 <= now - hit[0] < 86400:
            row["asked_s"], matches = hit[0], json.loads(hit[1])
        elif budget > 0:
            budget -= 1
            row["asked_s"] = now
            try:
                matches = ask(pit)
            except OSError:
                row["state"] = "failed"
                continue
            cache.execute("INSERT OR REPLACE INTO replies VALUES (?, ?, ?)", (key, now, json.dumps(matches)))
        else:
            continue
        row["state"] = "found" if matches else "empty"
        row["visits"] = []
        for code, when in matches:
            visit = f"{pit}/{code}"
            visits.append({"id": visit, "inspected_s": when})
            row["visits"].append(visit)
    return {"search": searches, "visit": visits}
