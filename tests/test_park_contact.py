"""A contact has the same station before and after a cut in the walk."""

import math
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

Line = list[list[int]]


def _side(line: int) -> int:
    side = core.list_new()
    core.list_add(side, line)
    return side


@pytest.mark.parametrize(
    ("mode", "left", "right", "divisor"),
    [
        (0, [[-18, 0], [-3, 0], [3, 0], [18, 0]], [[-3, 2], [3, -2]], 8),
        (3, [[0, 0], [594, 596]], [[297, 298], [1, 597], [-3, 3]], 8),
        (0, [[0, 0], [33178, 0]], [[0, 101], [33178, -202]], 3),
        (3, [[0, 0], [19093, 0]], [[0, 101], [19093, -404]], 5),
        (0, [[0, 0], [1000, 0]], [[0, 148], [1000, -7104]], 49),
    ],
    ids=["paired-midpoint", "nearest-tip-after-switch", "paired-third", "nearest-fifth", "paired-trim-boundary"],
)
def test_contact_in_either_direction(mode: int, left: Line, right: Line, divisor: int) -> None:
    use = Use(Path("tests/park"))
    for a in (left, left[::-1]):
        for b in (right, right[::-1]):
            rows = {"crs": "OGC:CRS84", "slide": [{"id": "A", "geometry": a}, {"id": "B", "geometry": b}]}
            with closing(Map.of_rows(use.schema, rows)):
                core.begin(0, -1)
                whole = core.along_open(mode, _side(0), _side(1))
                length = core.along_stat(whole, 4, 0)
                trim = length / divisor
                expected = length / 2 if divisor == 8 else trim if a == left else length - trim
                for section in (whole, core.along_slice(whole, 1, trim, 0)):
                    least = core.along_read(section, 0, 0)
                    assert core.reading_length(least, 0) == 0, rows
                    after = core.reading_length(least, 1)
                    assert after == expected
                    assert core.reading_length(core.along_read(whole, 2, after), 0) == 0
                    walk = core.along_walk(section)
                    readings = [int(core.list_at(walk, i)) for i in range(core.list_count(walk))]
                    assert next(core.reading_length(r, 1) for r in readings if core.reading_length(r, 0) == 0) == after
                # A cut just short of the crossing excludes it, on either side.
                for lo, hi in [(0.0, math.nextafter(expected, 0)), (math.nextafter(expected, length), length)]:
                    cut = core.along_slice(whole, 2, lo, hi)
                    assert core.reading_length(core.along_read(cut, 0, 0), 0) > 0


def test_passage_reports_the_first_of_two_contacts() -> None:
    use = Use(Path("tests/park"))
    left = [[0, 0], [594, 596], [1, 597]]
    right = [[297, 298], [1, 597], [-3, 3]]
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
                assert finding["at"] == finding["shown"]["beside"] == {"lon_ndeg": 297, "lat_ndeg": 298}


def test_trim_starts_in_an_overlap() -> None:
    use = Use(Path("tests/park"))
    # One straight walk covers eight equal steps, the other its middle
    # four. They coincide over an interval, but are level in progress
    # only at the midpoint.
    for a in ([[0, 0], [2504, 0]], [[2504, 0], [0, 0]]):
        for b in ([[626, 0], [1878, 0]], [[1878, 0], [626, 0]]):
            rows = {"crs": "OGC:CRS84", "slide": [{"id": "A", "geometry": a}, {"id": "B", "geometry": b}]}
            with closing(Map.of_rows(use.schema, rows)):
                core.begin(0, -1)
                for mode in (0, 3):
                    whole = core.along_open(mode, _side(0), _side(1))
                    length = core.along_stat(whole, 4, 0)
                    for trim in (0.0, length * 3 / 8):
                        section = core.along_slice(whole, 1, trim, 0)
                        least = core.along_read(section, 0, 0)
                        assert core.reading_length(least, 0) == 0
                        expected = length / 2 if mode == 0 else max(trim, length / 4)
                        assert core.reading_length(least, 1) == expected
