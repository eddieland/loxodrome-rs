"""Check every unordered pair, without using the engine's search or distances."""

import json
import math
import random
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from itertools import combinations
from pathlib import Path

from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

from tests.test_park_links import Answers, Row, _answers, _module

DEG = 10**9
HALF = 180 * DEG
POLE = 90 * DEG


def _distance_um(a: list[int], b: list[int], polar: bool) -> float:
    """Local WGS84 scales at latitude 0 and 90, for parks only a few metres across."""
    (x, y), (w, z) = a, b
    delta = (w - x + HALF) % (2 * HALF) - HALF
    if polar:
        # Polar coordinates about the pole, with the first meridian as reference.
        angle = math.radians(delta / DEG)
        r = (POLE - abs(y)) * 111.693979559
        s = (POLE - abs(z)) * 111.693979559
        east, north = s * math.sin(angle), r - s * math.cos(angle)
    else:
        east, north = delta * 111.3194907933, (z - y) * 110.5742758216
    return math.hypot(round(east), round(north))


def _pairs(posts: list[Row], polar: bool) -> Answers:
    keys: Answers = Counter()
    for a, b in combinations(sorted(posts, key=lambda p: p["id"]), 2):
        distance = _distance_um(a["geometry"], b["geometry"], polar)
        # Search first, then compare the rounded distance with the one metre minimum.
        if distance <= 2_000_000:
            key = f"post.pair/{a['id']}@{b['id']}"
            keys["fail" if distance < 999_500 else "pass", key] += 1
    return keys


def _posts(rng: random.Random, polar: bool) -> Iterator[list[Row]]:
    if polar:
        points = [(0, POLE)]
        for _ in range(rng.randint(2, 11)):
            points.append((rng.randrange(-HALF, HALF), POLE - rng.randrange(1, 24000)))
    else:
        # Include pairs close to the rounding boundary and to the search horizon.
        points = [(0, 0), (rng.choice([8978, 8979, 17966, 17967]), 0)]
        for _ in range(rng.randint(1, 10)):
            points.append((rng.randrange(-20000, 20000), rng.randrange(-20000, 20000)))
    for flip in [False, True]:
        posts: list[Row] = []
        for i, (x, y) in enumerate(points):
            if flip:
                x, y = -x, -y
                if abs(y) != POLE:
                    shift = 72 * DEG if polar else HALF
                    x = (x + shift + HALF) % (2 * HALF) - HALF
            # Give the pair to the opposite end on the second map.
            name = chr(ord("Z") - i if flip else ord("A") + i)
            posts.append({"id": name, "geometry": [x, y]})
        rng.shuffle(posts)
        yield posts


def test_pairs_across_cuts(tmp_path: Path) -> None:
    use = Use(Path("tests/park"))
    worker = Pieces(use.schema.layout, [_module(use, "post.pair", tmp_path)], record_passes=True)
    rng = random.Random(379)
    with closing(Judge(use.schema, use.rule("post.pair"))) as judge:
        for _ in range(64):
            for polar in [False, True]:
                for posts in _posts(rng, polar):
                    rows = {"crs": "OGC:CRS84", "post": posts}
                    expected = _pairs(posts, polar)
                    with closing(Map.of_rows(use.schema, rows)):
                        said = judge.all(record_passes=True)
                        assert _answers(said.passed or [], said.findings, said.gaps) == expected, rows
                    cut = worker.cut(json.dumps(rows), [[0], [0]])
                    replies = [worker.work(p, data) for p, data in zip(cut["plan"]["pieces"], cut["rows"])]
                    report = worker.join(cut["plan"], reversed(replies))["report"]
                    assert not report["stopped"]
                    assert _answers(report["passed"], report["findings"], report["gaps"]) == expected, rows
