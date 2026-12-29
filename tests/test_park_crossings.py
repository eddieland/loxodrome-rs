"""Solve the intersections in a drawing grid before putting either line on Earth."""

import math
import random
from collections import Counter
from contextlib import closing
from fractions import Fraction
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.load import Use, schema_at
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

from tests.park_checks import Answers, Row, compare, module

Point = tuple[int, int]
Line = list[Point]


def _contacts(a: Point, b: Point, c: Point, d: Point) -> set[Fraction]:
    # Solve a + t(b-a) = c + u(d-c) for the two parameters.
    x, y = b[0] - a[0], b[1] - a[1]
    v, w = d[0] - c[0], d[1] - c[1]
    p, q = c[0] - a[0], c[1] - a[1]
    det = x * w - y * v
    if det:
        t, u = Fraction(p * w - q * v, det), Fraction(p * y - q * x, det)
        return {t} if 0 <= t <= 1 and 0 <= u <= 1 else set()
    if p * y != q * x:
        return set()
    # On one straight line the overlap is an interval on either nonconstant axis.
    i = 0 if x else 1
    lo, hi = sorted(Fraction(e[i] - a[i], b[i] - a[i]) for e in (c, d))
    lo, hi = max(lo, Fraction(0)), min(hi, Fraction(1))
    return {lo, hi} if lo <= hi else set()


def _stations(left: Line, right: Line) -> list[Fraction]:
    return sorted(
        {
            i + t
            for i, (a, b) in enumerate(zip(left, left[1:]))
            for c, d in zip(right, right[1:])
            for t in _contacts(a, b, c, d)
        }
    )


def _meets_itself(line: Line) -> bool:
    for i, (a, b) in enumerate(zip(line, line[1:])):
        for j in range(i + 1, len(line) - 1):
            contacts = _contacts(a, b, line[j], line[j + 1])
            # Adjacent edges always touch. Their shared run must have length.
            adjacent = j == i + 1 or (i == 0 and j == len(line) - 2 and line[0] == line[-1])
            if len(contacts) > int(adjacent):
                return True
    return False


def _height(z: list[int | None], station: Fraction) -> float | None:
    i = int(station)
    a = z[i]
    if a is None or station == i:
        return None if a is None else a * 1000
    b = z[i + 1]
    return None if b is None else float((a + (station - i) * (b - a)) * 1000)


def _line(rng: random.Random) -> Line:
    line: Line = []
    size = rng.randint(2, 7)
    while len(line) < size:
        p = (rng.randint(-2, 2), rng.randint(-2, 2))
        if not line or p != line[-1]:
            line.append(p)
    return line


def _draw(turn: int, line: Line, heights: list[int | None]) -> list[list[int | None]]:
    result: list[list[int | None]] = []
    for (x, y), h in zip(line, heights):
        if turn & 1:
            x, y = -y, x
        if turn & 2:
            x = -x
        result.append([313 * x + turn * 50000, 101 * y, h])
    return result


def test_crossing_surveys() -> None:
    schema = schema_at(Path("tests/park"))
    prop = schema.property(schema.module.Chute, "geometry").number
    rng = random.Random(318)
    for _ in range(256):
        left, right = _line(rng), _line(rng)
        z = [rng.choice([None, 0, -3, 5, 11]) for _ in left]
        stations = _stations(left, right)
        retraced = _meets_itself(left)
        # Near the equator steps of 313 and 101 ndeg project to 34843.0006
        # and 11168.0019 µm. Snapping is affine throughout this tiny lattice.
        for turn in range(4):
            rows = [
                {"id": "L", "geometry": _draw(turn, left, z)},
                {"id": "R", "geometry": _draw(turn, right, [None] * len(right))},
            ]
            with closing(Map.of_rows(schema, {"crs": "OGC:CRS84", "chute": rows})):
                core.begin(0, -1)
                ticket = core.geometry_of(0, prop, 2)
                hits = core.crossings(0, 1)
                assert core.list_count(hits) == len(stations), (rows, stations)
                own = core.list_count(core.own_crossings(0))
                assert own >= 0 and bool(own) == retraced, rows
                profile = core.along_open(3, _side(0), _side(1))
                least = core.along_read(profile, 0, 0)
                minimum = core.reading_length(least, 0)
                assert math.isfinite(minimum) and (minimum == 0) == bool(stations), (rows, minimum)
                if stations:
                    after = core.reading_length(least, 1)
                    assert core.reading_length(core.along_read(profile, 2, after), 0) == 0
                    # The first station follows actual chord lengths, before
                    # snapping to the projected grid. Use local scales here.
                    path = [(-y, x) for x, y in left] if turn & 1 else left
                    lengths = [
                        math.hypot((b[0] - a[0]) * 34843.000618, (b[1] - a[1]) * 11168.001858)
                        for a, b in zip(path, path[1:])
                    ]
                    first = float(stations[0])
                    expected = sum(d * min(1.0, max(0.0, first - i)) for i, d in enumerate(lengths))
                    assert math.isclose(after, expected, abs_tol=1e-6), (rows, stations, after)
                for i, t in enumerate(stations):
                    place = int(core.list_at(hits, i))
                    wanted = _height(z, t)
                    assert core.knows_height(ticket, place) == int(wanted is not None), (rows, t)
                    actual = core.geometry_height(ticket, place)
                    if wanted is None:
                        assert math.isnan(actual)
                    else:
                        assert math.isclose(actual, wanted, abs_tol=1e-9), (rows, t, wanted, actual)


def _side(line: int) -> int:
    side = core.list_new()
    core.list_add(side, line)
    return side


def test_contact_at_equal_fractions() -> None:
    schema = schema_at(Path("tests/park"))
    rng = random.Random(539)
    for _ in range(160):
        m, n = rng.randint(3, 12), rng.randint(3, 12)
        shift = rng.choice([0, 1])
        first = [(0, 0), (64, 0)]
        second = [(m, m), (64 - n + shift, -n)]
        # The lines always cross. Matching stations reach the same
        # northing at m/(m+n). Do their eastings agree there too?
        t = Fraction(m, m + n)
        together = 64 * t == m + (64 - n + shift - m) * t
        for turn in range(4):
            rows = [
                {"id": name, "geometry": _draw(turn, line, [None, None])}
                for name, line in [("L", first), ("R", second)]
            ]
            with closing(Map.of_rows(schema, {"crs": "OGC:CRS84", "chute": rows})):
                core.begin(0, -1)
                profile = core.along_open(0, _side(0), _side(1))
                trim = core.along_stat(profile, 4, 0) / 7
                for section in (profile, core.along_slice(profile, 1, trim, 0)):
                    minimum = core.reading_length(core.along_read(section, 0, 0), 0)
                    assert math.isfinite(minimum) and (minimum == 0) == together, (rows, t, minimum)


def _survey(rng: random.Random) -> tuple[Row, Answers]:
    n = rng.randint(2, 7)
    # Each partner zigzags across a subset of the measured vertices.
    # At a vertex the adjacent heights are irrelevant.
    heights = [rng.choice([None, 0, 1499, 1500, 1501, 1700, -1500]) for _ in range(n)]
    left: Row = {"id": "L", "geometry": [[i * 626, 0, h] for i, h in enumerate(heights)], "is_wet": True}
    answer: Answers = Counter()
    others: list[Row] = []
    for k in range(rng.randint(1, 4)):
        name = f"R{k}"
        steps = sorted(rng.sample(range(n), rng.randint(1, n)))
        plan: list[list[int | None]] = []
        for j, i in enumerate(steps):
            d = 101 if j % 2 else -101
            other = rng.choice([None, -1, 0, 1, 100, 1500])
            plan.extend([[626 * i, d, 0], [626 * i, 0, other], [626 * i, -d, 0]])
            h = heights[i]
            outcome = "gap" if h is None or other is None else "fail" if abs(h - other) < 1500 else "pass"
            answer[outcome, f"chute.crossings/L@{name}#{i}"] += 1
        others.append({"id": name, "is_wet": False, "geometry": plan})
    chutes = [left, *others]
    rng.shuffle(chutes)
    return {"crs": "OGC:CRS84", "chute": chutes}, answer


def test_each_partner_keeps_its_own_height_gaps(tmp_path: Path) -> None:
    rng = random.Random(883)
    use = Use(Path("tests/park"))
    name = "chute.crossings"
    worker = Pieces(use.schema.layout, [module(use, name, tmp_path)], record_passes=True)
    with closing(Judge(use.schema, use.rule(name))) as judge:
        for _ in range(128):
            rows, expected = _survey(rng)
            compare(use, [judge], worker, rows, expected)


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
