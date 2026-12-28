"""Compare forward and reverse readings on the same small park, whole and cut."""

import json
import random
from collections import Counter
from contextlib import ExitStack, closing
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

Row = dict[str, Any]
Answers = Counter[tuple[str, str]]


def _module(use: Use, name: str, folder: Path) -> bytes:
    rule = use.rule(name)
    said = folder / f"{name}.json"
    said.write_text(rule.said(use.schema))
    wasm = folder / f"{name}.wasm"
    assert core.command("compile", [str(rule.file), str(said), str(wasm), str(rule.times)]) == 0
    return wasm.read_bytes()


def _answers(passed: list[str], findings: list[Row], gaps: list[Row]) -> Answers:
    counts = Counter(("pass", key) for key in passed)
    counts.update(("fail", f["key"]) for f in findings if not f["rule"].startswith("schema."))
    counts.update(("gap", g["key"]) for g in gaps)
    return counts


def _park(rng: random.Random) -> Row:
    posts = [{"id": p, "geometry": [rng.randrange(-2, 3) * 20000, 0]} for p in "ABC"[: rng.randint(1, 3)]]
    rows: Row = {"crs": "OGC:CRS84", "post": posts, "slide": [], "net": []}
    for i in range(rng.randint(1, 5)):
        x = rng.randrange(-2, 3) * 20000
        frame: Row = {"id": f"F{i}", "geometry": [[x, 0], [x, 500]], "age_group": rng.choice(["toddlers", None, "all"])}
        if rng.randrange(6):
            frame["posts"] = rng.choices([p["id"] for p in posts] + ["away"], k=rng.randrange(5))
        rows[rng.choice(["net", "slide"])].append(frame)
    if rng.randrange(9) == 0:
        del rows["net"]
    return rows


def _expected(rows: Row) -> Answers:
    # A written post can be away. That does not put another post's load in doubt.
    frames = rows.get("net", []) + rows["slide"]
    positions = {p["id"]: p["geometry"][0] for p in rows["post"]}
    expected: Answers = Counter()
    for post in positions:
        if "net" not in rows or any("posts" not in f for f in frames):
            result = "gap"
        else:
            count = sum(post in f["posts"] and f["age_group"] != "all" for f in frames)
            result = "fail" if count >= 2 else "pass"
        expected[result, f"post.load/{post}"] += 1
    for f in frames:
        key = f"post.tether/{f['id']}"
        if not f.get("posts"):
            expected["gap", key] += 1
        for post in f.get("posts", []):
            # At this latitude one step is over two metres. Tethers allow 1.5 m.
            if post not in positions:
                result = "gap"
            else:
                result = "pass" if positions[post] == f["geometry"][0][0] else "fail"
            expected[result, f"{key}/{post}"] += 1
    return expected


def _renamed(rows: Row) -> Row:
    # Change id order and move the whole park across the cuts.
    moved: Row = {"crs": rows["crs"]}
    names = {"A": "west", "B": "east", "C": "gate", "away": "gone"}
    for kind in ("slide", "net", "post"):
        if kind not in rows:
            continue
        moved[kind] = []
        for row in reversed(rows[kind]):
            new = dict(row)
            new["id"] = names.get(row["id"], "ride" + row["id"])
            if "posts" in row:
                new["posts"] = [names[p] for p in reversed(row["posts"])]
            if kind == "post":
                new["geometry"] = [9000 - row["geometry"][0], 0]
            else:
                new["geometry"] = [[9000 - x, y] for x, y in row["geometry"]]
            moved[kind].append(new)
    return moved


def test_posts_in_both_directions(tmp_path: Path) -> None:
    rng = random.Random(3928)
    use = Use(Path("tests/park"))
    names = ["post.load", "post.tether"]
    worker = Pieces(use.schema.layout, [_module(use, name, tmp_path) for name in names], record_passes=True)
    with ExitStack() as stack:
        judges = [stack.enter_context(closing(Judge(use.schema, use.rule(name)))) for name in names]
        for _ in range(128):
            original = _park(rng)
            for rows in (original, _renamed(original)):
                expected = _expected(rows)
                whole: Answers = Counter()
                with closing(Map.of_rows(use.schema, rows)):
                    for judge in judges:
                        said = judge.all(record_passes=True)
                        whole.update(_answers(said.passed or [], said.findings, said.gaps))
                assert whole == expected, (rows, whole - expected, expected - whole)
                owners = {p["id"]: (rng.randrange(2), rng.randrange(2)) for p in rows["post"]}
                cut = worker.cut(json.dumps(rows), [[0], [0]], owners=owners)
                replies = [worker.work(piece, data) for piece, data in zip(cut["plan"]["pieces"], cut["rows"])]
                joined = worker.join(cut["plan"], reversed(replies))
                report = joined["report"]
                assert not report["stopped"]
                actual = _answers(report["passed"], report["findings"], report["gaps"])
                assert actual == expected, (rows, actual - expected, expected - actual)
                # One job per first id. A gap on any occurrence wins even
                # when other occurrences give both passes and findings.
                jobs: dict[tuple[str, str], set[str]] = {}
                for outcome, key in expected:
                    rule, first, *_ = key.split("/")
                    jobs.setdefault((rule, first), set()).add(outcome)
                assert len(joined["jobs"]) == len(jobs)
                for job in joined["jobs"]:
                    outcomes = jobs[names[job["rule"]], job["first"]]
                    status = "no_verdict" if "gap" in outcomes else "findings" if "fail" in outcomes else "passed"
                    assert job["status"] == status, (rows, job)
