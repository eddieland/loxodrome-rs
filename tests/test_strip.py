"""The park measurement, including the joins missing from three separate tests."""

import json
import math
import random
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path

import pytest
from loxodrome.rules import Line, NoVerdict, Place, core
from loxodrome.rules.load import Use
from loxodrome.rules.measurement import Asked
from loxodrome.rules.run import Judge, Map

from tests.park.kinds import Post, Slide, crossings, direction_deg, own_crossings, strip_crossings

PARK = Use(Path("tests/park"))
Pair = tuple[int, int]


@contextmanager
def _sides(left: list[Pair], right: list[Pair], home: Pair = (0, 0)) -> Generator[tuple[Place, Slide, Slide]]:
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": "P", "geometry": home}],
        "slide": [{"id": name, "geometry": points, "posts": ["P"]} for name, points in zip("LR", (left, right))],
        "net": [],
    }
    with closing(Map.of_rows(PARK.schema, rows)) as on, Asked(PARK.schema, ["strip_crossings"], "post.strip", 1).here():
        assert not on.findings
        [post] = core.things(PARK.schema.kinds.index(Post))
        a, b = [Slide(i) for i in core.things(PARK.schema.kinds.index(Slide))]
        core.begin(post, -1)
        yield Post(post).place(), a, b


def _position(handle: int) -> Pair:
    return int(core.place_lon_ndeg(handle)), int(core.place_lat_ndeg(handle))


def test_the_far_join_can_cut_a_side() -> None:
    left, right = json.loads(Path("tests/park/strip.json").read_text())["slide"]
    with _sides(left["geometry"], right["geometry"]) as (_, a, b):
        assert crossings(a, b) == own_crossings(a) == own_crossings(b) == []
        [at] = strip_crossings(a, b)
        assert _position(at._n) == (8983, 8221)


def test_only_a_known_simple_strip_passes() -> None:
    rows = json.loads(Path("tests/park/strip.json").read_text())
    right = rows["slide"][1]
    right["geometry"] = [[8983, 0], [8983, 9044]]
    with closing(Map.of_rows(PARK.schema, rows)) as on, closing(Judge(PARK.schema, PARK.rule("post.strip"))) as judge:
        assert judge.all(record_passes=True).passed == ["post.strip/P"]
        del right["posts"]
        on.change({"crs": rows["crs"], "slide": [right]})
        outcome = judge.all(record_passes=True)
        assert not outcome.passed and not outcome.findings
        assert [(g["reason"], g["about"]) for g in outcome.gaps] == [("unknown_incoming", "R")]


def test_touches_and_returns_come_once_in_outline_order() -> None:
    left = [(0, 0), (0, 10000), (0, 20000)]
    with _sides(left, [(10000, 0), (0, 10000), (10000, 20000)]) as (_, a, b):
        assert [_position(p._n) for p in strip_crossings(a, b)] == [left[1]]
        assert [_position(p._n) for p in strip_crossings(a, a)] == left
    with _sides(left, [(10000, 0), (-10000, 10000), (10000, 20000)]) as (_, a, b):
        assert [_position(p._n) for p in strip_crossings(a, b)] == [(0, 5000), (0, 15000)]
    for right in [[left[0], (10000, 10000)], [(10000, 0), left[-1]], [(10000, 0), (10000, 10000000)]]:
        with _sides(left, right) as (_, a, b):
            assert strip_crossings(a, b) == []


def test_three_cuts_in_order_along_the_far_join_even_with_a_distant_post() -> None:
    left = [(0, 0), (0, 10000)]
    right = [(10000, 0), (10000, 14000), (13000, 5000), (16000, 14000), (18000, 7000)]
    for home in (left[0], (30_000_000_000, 40_000_000_000)):
        with _sides(left, right, home) as (_, a, b):
            assert [_position(p._n) for p in strip_crossings(a, b)] == [(10000, 8333), (12000, 8000), (13895, 7684)]


def test_either_join_can_turn_back_including_at_the_seam() -> None:
    # At 60 degrees, one step east is 56 micrometers and two are 112.
    y = 60_000_000_000
    left = [(0, y), (0, y + 100000)]
    for drift in (0, 1, 2):
        near = [(drift, y + 20000), (50000, y + 100000)]
        far = [(50000, y), (drift, y + 80000)]
        for i, right in enumerate((near, far)):
            with _sides(left, right, left[0]) as (_, a, b):
                expected = [left[i]] if drift < 2 else []
                if drift == 0:
                    # The end of the right side also touches the left.
                    expected = sorted([left[i], right[i]])
                assert [_position(p._n) for p in strip_crossings(a, b)] == expected


def test_a_collapsed_or_distant_side_cannot_pass() -> None:
    rows = json.loads(Path("tests/park/strip.json").read_text())
    right = rows["slide"][1]
    right["geometry"] = [[0, 0], [0, 0]]
    with closing(Map.of_rows(PARK.schema, rows)) as on:
        assert [f["rule"] for f in on.findings] == ["schema.geometry"]
    y = 89_999_999_999
    with _sides([(0, y), (1, y)], [(2, y), (3, y)], (0, y)) as (_, a, b):
        with pytest.raises(NoVerdict):
            strip_crossings(a, b)
    with _sides([(0, 0), (0, 100)], [(1, 0), (1, 100)]) as (_, a, b):
        made = core.line_new()
        for _ in range(2):
            core.line_add(made, b.start()._n)
        with pytest.raises(NoVerdict):
            strip_crossings(a, Line(made))
    right["geometry"] = [[-180000000000, 0], [-180000000000, 10000]]
    with closing(Map.of_rows(PARK.schema, rows)), closing(Judge(PARK.schema, PARK.rule("post.strip"))) as judge:
        outcome = judge.all(record_passes=True)
        assert not outcome.passed and not outcome.findings
        assert [(g["reason"], g["about"]) for g in outcome.gaps] == [("too_short", "R")]


def test_long_sides_can_cross_on_the_last_step() -> None:
    left = [(0, i * 1000) for i in range(10000)]
    right = [(10000, y) for _, y in left]
    with _sides(left, right) as (_, a, b):
        assert strip_crossings(a, b) == []
    right[-1] = (-10000, left[-1][1])
    with _sides(left, right) as (_, a, b):
        [at] = strip_crossings(a, b)
        assert _position(at._n) == (0, left[-1][1] - 500)


def _slow(ring: list[complex]) -> list[complex]:
    """Try every pair. Turn each edge onto the real axis and cut it at height zero."""
    edges = [(a, b) for a, b in zip(ring, ring[1:] + ring[:1]) if a != b]
    found: list[complex] = []
    for i, (a, b) in enumerate(edges):
        cuts = []
        for j in range(i + 1, len(edges)):
            c, d = edges[j]
            follows = j == i + 1
            seam = i == 0 and j == len(edges) - 1
            if follows or seam:
                short, long = sorted((b - a, d - c), key=abs)
                back = -short / long * abs(long)
                if back.real > 0 and (abs(back.imag) < 1e-6 or (back.real > 100 and abs(back.imag) <= 100)):
                    if seam:
                        cuts.append(0.0)
                    if follows:
                        cuts.append(1.0)
                continue
            u, v = (c - a) / (b - a), (d - a) / (b - a)
            if u.imag == v.imag == 0:
                low, high = sorted((u.real, v.real))
                if low <= 1 and high >= 0:
                    cuts.extend([max(0.0, low), min(1.0, high)])
            elif u.imag * v.imag <= 0:
                cuts.append(u.real + (v.real - u.real) * u.imag / (u.imag - v.imag))
        for t in sorted(cuts):
            if -1e-12 <= t <= 1 + 1e-12:
                found.append(a + t * (b - a))
    return found


def test_random_strips_against_all_pairs() -> None:
    rng = random.Random(8951)
    for i in range(24):
        lon = 179.99999 if i == 0 else rng.randrange(-180, 180)
        lat = rng.randrange(-89, 90)
        for turn in range(0, 360, 11):
            left, right = [
                [
                    _position(core.place_at(lat, lon, turn, rng.uniform(-20, 20), rng.uniform(-20, 20)))
                    for _ in range(rng.randint(minimum, 10))
                ]
                for minimum in (2, 3)
            ]
            if turn % 3 == 0:
                right[0] = left[0]
            if turn % 4 == 0:
                right[-1] = left[-1]
            if turn % 5 == 0:
                left.insert(1, left[0])
            with _sides(left, right, (round(lon * 1e9), round(lat * 1e9))) as (origin, a, b):
                # Recover the actual drawing in micrometers after rounding to nanodegrees.
                def xy(p: Place) -> complex:
                    angle = math.radians(direction_deg(origin, p) or 0)
                    d = origin.distance_to(p).count("um")
                    return complex(round(d * math.sin(angle)), round(d * math.cos(angle)))

                # Two cuts can land on the same nanodegree. Keep the first.
                pins: dict[Pair, complex] = {}
                for q in _slow([xy(p) for p in a.places() + b.places()[::-1]]):
                    pins.setdefault(_position(core.place_at(lat, lon, 0, q.real / 1e6, q.imag / 1e6)), q)
                got = [xy(p) for p in strip_crossings(a, b)]
                # Returning to the map grid moves each pin by at most half a grid diagonal.
                assert got == pytest.approx(list(pins.values()), rel=0, abs=81), (lon, lat, turn, left, right)
