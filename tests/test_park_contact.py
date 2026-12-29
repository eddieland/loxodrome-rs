"""A tip on the walk gives a true zero and can be the first of two minima."""

import math
import random
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import core
from loxodrome.rules.load import Use, schema_at
from loxodrome.rules.run import Judge, Map

Line = list[list[int]]


def _side(line: int) -> int:
    side = core.list_new()
    core.list_add(side, line)
    return side


@pytest.mark.parametrize("east", [0, 1])
def test_a_tip_on_the_walk_after_a_nearest_switch(east: int) -> None:
    use = Use(Path("tests/park"))
    left = [[east, 0], [594 + east, 596]]
    right = [[297 + east, 298], [1 + east, 597], [-3 + east, 3]]
    # The first tip of B is the midpoint of A in the projected drawing.
    for a in (left, left[::-1]):
        for b in (right, right[::-1]):
            rows = {"crs": "OGC:CRS84", "slide": [{"id": "A", "geometry": a}, {"id": "B", "geometry": b}]}
            with closing(Map.of_rows(use.schema, rows)):
                core.begin(0, -1)
                whole = core.along_open(3, _side(0), _side(1))
                length = core.along_stat(whole, 4, 0)
                for section in (whole, core.along_slice(whole, 1, length / 8, 0)):
                    least = core.along_read(section, 0, 0)
                    assert core.reading_length(least, 0) == 0, rows
                    after = core.reading_length(least, 1)
                    assert after == length / 2
                    assert core.reading_length(core.along_read(whole, 2, after), 0) == 0


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ([[0, 0], [27, 0]], [[1, 0], [27, 1], [27, 0]]),
        ([[0, 0], [594, 596], [1, 597]], [[297, 298], [1, 597], [-3, 3]]),
    ],
)
def test_passage_reports_the_first_of_two_contacts(left: Line, right: Line) -> None:
    use = Use(Path("tests/park"))
    x, y = right[0]
    with closing(Judge(use.schema, use.rule("post.passage"))) as judge:
        for b in (right, right[::-1]):
            rows = {
                "crs": "OGC:CRS84",
                "post": [{"id": "P", "geometry": [0, 0]}],
                "net": [],
                "slide": [
                    {"id": "A", "posts": ["P"], "geometry": left},
                    {"id": "B", "posts": ["P"], "geometry": b},
                ],
            }
            with closing(Map.of_rows(use.schema, rows)):
                [finding] = judge.all().findings
                assert finding["measured"] == 0
                assert finding["at"] == finding["shown"]["beside"] == {"lon_ndeg": x, "lat_ndeg": y}


def test_a_tip_on_a_long_straight_walk() -> None:
    schema = schema_at(Path("tests/park"))

    def check(tip: int, end: int, x: int, y: int, lift: int) -> None:
        # On the equator the tip is inside the walk. Moving it one
        # nanodegree north leaves the entire second line on one side.
        rows = [
            {"id": "L", "geometry": [[0, 0, None], [end, 0, None]]},
            {"id": "R", "geometry": [[tip, lift, None], [x, y, None]]},
        ]
        with closing(Map.of_rows(schema, {"crs": "OGC:CRS84", "chute": rows})):
            core.begin(0, -1)
            profile = core.along_open(3, _side(0), _side(1))
            least = core.along_read(profile, 0, 0)
            minimum = core.reading_length(least, 0)
            assert math.isfinite(minimum) and (minimum == 0) == (lift == 0), (rows, minimum)
            if lift == 0:
                after = core.reading_length(least, 1)
                assert core.reading_length(core.along_read(profile, 2, after), 0) == 0

    check(15_819_531, 15_891_252, 7474, 9_528_431, 0)
    rng = random.Random(712)
    for _ in range(128):
        tip, end = sorted(rng.sample(range(1, 18_000_000), 2))
        x, y = rng.randint(-12_000_000, 12_000_000), rng.randint(1, 15_000_000)
        for lift in (0, 1):
            check(tip, end, x, y, lift)
