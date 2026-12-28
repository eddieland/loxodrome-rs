"""Compare forward and reverse readings on the same small park, whole and cut."""

import random
from collections import Counter
from contextlib import ExitStack, closing
from pathlib import Path

from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge

from tests.park_checks import Answers, Row, compare, module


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
    worker = Pieces(use.schema.layout, [module(use, name, tmp_path) for name in names], record_passes=True)
    with ExitStack() as stack:
        judges = [stack.enter_context(closing(Judge(use.schema, use.rule(name)))) for name in names]
        for _ in range(128):
            original = _park(rng)
            for rows in (original, _renamed(original)):
                expected = _expected(rows)
                owners = {p["id"]: (rng.randrange(2), rng.randrange(2)) for p in rows["post"]}
                received = compare(use, judges, worker, rows, expected, owners)
                # One job per first id. A gap on any occurrence wins even
                # when other occurrences give both passes and findings.
                jobs: dict[tuple[str, str], set[str]] = {}
                for outcome, key in expected:
                    rule, first, *_ = key.split("/")
                    jobs.setdefault((rule, first), set()).add(outcome)
                assert len(received) == len(jobs)
                for job in received:
                    outcomes = jobs[names[job["rule"]], job["first"]]
                    status = "no_verdict" if "gap" in outcomes else "findings" if "fail" in outcomes else "passed"
                    assert job["status"] == status, (rows, job)


def test_damaged_frames_in_reverse_lists(tmp_path: Path) -> None:
    rng = random.Random(34088)
    use = Use(Path("tests/park"))
    worker = Pieces(use.schema.layout, [module(use, "post.load", tmp_path)], record_passes=True)
    with closing(Judge(use.schema, use.rule("post.load"))) as judge:
        for _ in range(128):
            posts = [{"id": p, "geometry": [0, 0]} for p in "PQR"]
            rows: Row = {"crs": "OGC:CRS84", "post": posts, "slide": [], "net": []}
            for k in range(rng.randint(1, 7)):
                frame: Row = {
                    "id": rng.choice(["F0", "F1", "F2", f"S{k}", ""]),
                    "geometry": rng.choice([[[0, 0], [100, 200]], [], [[0, 0], [0, 200]]]),
                }
                if rng.random() < 0.95:
                    frame["posts"] = rng.choices(["P", "Q", "R", "away"], k=rng.randrange(5))
                if rng.random() < 0.95:
                    frame["age_group"] = rng.choice([None, "toddlers", "all", "unknown"])
                rows[rng.choice(["net", "slide"])].append(frame)
            frames = rows["net"] + rows["slide"]
            claims = Counter(f["id"] for f in frames)
            expected: Answers = Counter()
            for post in "PQR":
                # An unreadable list could include any post. A known list
                # on a rejected frame still tells us which posts it affects.
                listed = [f for f in frames if post in f.get("posts", [])]
                damaged = any(
                    not f["id"]
                    or claims[f["id"]] > 1
                    or not f["geometry"]
                    or f.get("age_group", "unknown") == "unknown"
                    for f in listed
                )
                if damaged or any("posts" not in f for f in frames):
                    outcome = "gap"
                else:
                    outcome = "fail" if sum(f["age_group"] != "all" for f in listed) >= 2 else "pass"
                expected[outcome, f"post.load/{post}"] += 1
            compare(use, [judge], worker, rows, expected)
