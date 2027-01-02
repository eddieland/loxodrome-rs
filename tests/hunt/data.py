"""Exercise the map words and the park's actual measurement module."""

import math
import re
from contextlib import closing
from fractions import Fraction as Q
from itertools import pairwise
from pathlib import Path
from random import Random
from typing import Any

from loxodrome.rules import Length, core, incoming, mm
from loxodrome.rules.load import Use
from loxodrome.rules.measurement import Asked
from loxodrome.rules.run import Judge, Map

from tests.park.kinds import (
    Chute,
    Post,
    Slide,
    closest,
    drops,
    for_toddlers,
    how_many,
    leaning,
    rope,
    sand,
    steepest,
    strip_crossings,
    total,
)

from . import earth as e
from . import park
from . import plane as p
from .check import CRS, PARK, close, entries, handles, position

MEASURES = [
    "drops",
    "steepest",
    "sand",
    "total",
    "for_toddlers",
    "leaning",
    "how_many",
    "rope",
    "closest",
    "strip_crossings",
]


def quantities() -> None:
    """Check whole base units, then the separate rounding in the comparison unit."""
    factors = {"um": 1, "mm": 1000, "cm": 10000, "m": 1000000, "km": 1000000000, "in": 25400, "ft": 304800}
    for unit, factor in factors.items():
        for count in (-3, -1, 0, 1, 3, 1999):
            halfway = count / (2 * factor)
            for given in (math.nextafter(halfway, -math.inf), halfway, math.nextafter(halfway, math.inf)):
                # The documented input product rounds once to binary64.
                product = Q(float(Q(given) * factor))
                expected = e.whole(p.decimal(product))
                assert Length(given, unit).count("um") == expected
            centre = Q(count * factor, 2)
            for offset in (-1, 0, 1):
                base = centre + offset
                x = Length.of_base(float(base))
                y = Length(1, unit)
                assert x.count(unit) == x.part_of(y) == float(base / factor)
                assert x.rounded(unit).count("um") == e.whole(p.decimal(base / factor)) * factor
                assert x.part_of(mm(0)) == 0
                assert (x + y - x) == y
                assert abs(x * -2).count("um") == abs(2 * base)
                assert (x / 3).count("um") == float(base / 3)
                assert min(x, y).count("um") == min(base, factor)
                assert max(x, y).count("um") == max(base, factor)


def measurements() -> None:
    origin = (0, 0)
    # Two equal drops, two equidistant posts in reverse id order, a
    # repeated link and a pair of frame ends on the same circle.
    posts = {"Z": (0, 1000), "A": (0, -1000), "P": origin, "D": (0, 1)}
    groups: dict[str, Any] = {"Z": None, "P": "all", "D": "toddlers"}
    sides = [[(10000, 0), (10000, 20000)], [(-10000, 0), (-10000, 10000)]]
    links = ["Z", "A", "Z"]
    heights = [[7, 3, -1], [0, 0, 7]]
    rows = dict(
        crs=CRS,
        units={"pit": {"depth": "mm"}},
        post=[dict(id=k, geometry=v, **({"age_group": groups[k]} if k in groups else {})) for k, v in posts.items()],
        slide=[dict(id=k, geometry=line, posts=links) for k, line in zip("LR", sides)],
        net=[],
        pit=[
            dict(id="T", depth=7, geometry=dict(shell=[origin, (1000, 0), (0, 1000)])),
            dict(id="U", depth=None, geometry=dict(shell=[origin, (1000, 0), (0, 1000)])),
            dict(id="V", geometry=dict(shell=[origin, (1000, 0), (0, 1000)])),
        ],
        chute=[
            dict(id=k, geometry=[[i * 100, 0, z] for i, z in enumerate(zs)], into=pit)
            for k, zs, pit in zip("CB", heights, "TU")
        ],
    )
    with closing(Map.of_rows(PARK.schema, rows)) as on, Asked(PARK.schema, MEASURES, "post.strip", 1).here():
        assert not on.findings, on.findings
        ids = dict(zip(posts, core.things(3), strict=True))
        left, right = [Slide(n) for n in core.things(2)]
        core.begin(ids["P"], -1)
        for a, x in ids.items():
            assert core.kind(x) == 3
            assert core.drawing_state(x, -1) == core.drawing_state(x, 6) == 1
            for b, y in ids.items():
                assert core.precedes(x, y) == (a.encode() < b.encode())
            label = core.text_of(x, 7)
            if a not in groups or groups[a] is None:
                assert label == (-1 if a not in groups else -2)
            else:
                assert label >= 0 and Post(x).age_group == groups[a]
            count = 2 if a in links else 0
            assert core.link_count(x, 8) == count
            assert core.links_to(left._n, 4, x) == (a in links)
        assert core.written(left._n, 4) == core.link_count(left._n, 4) == len(links)
        assert [core.link_at(left._n, 4, i) for i in range(len(links))] == [ids[k] for k in links]
        assert math.isnan(core.list_at(handles(), 0))
        t, u, v = core.things(4)
        assert core.number_of(t, 10) == 7000 and core.number_of(u, 10) == math.inf and math.isnan(core.number_of(v, 10))
        here = Post(ids["P"]).place()
        squared = {k: p.sq(*park.drawing(origin, [origin, pt])) for k, pt in posts.items()}
        order = sorted(links, key=squared.__getitem__)
        assert [post._n for post in leaning(left, here)] == [ids[k] for k in order]
        for keys in (["Z", "A"], ["A", "Z"], ["A", "D", "Z"]):
            options = [Post(ids[k]) for k in keys]
            assert closest(options, [here])._n == ids[min(keys, key=squared.__getitem__)]
            assert how_many(options) == len(keys)
        assert how_many([]) == 0
        for keys in [[], ["D"], ["Z", "D"], ["P"]]:
            assert for_toddlers([Post(ids[k]) for k in keys]) == all(groups[k] == "toddlers" for k in keys)
        for line, zs, depth in zip(core.things(5), heights, [7, None], strict=True):
            chute = Chute(line)
            values = [a - b for a, b in pairwise(zs)]
            assert drops(chute) == [mm(z) for z in values]
            slope = steepest(chute)
            if max(values) > 0:
                assert slope is not None and position(slope._n) == (values.index(max(values)) * 100, 0)
            else:
                assert slope is None
            assert sand(chute) == (None if depth is None else mm(depth))
        for factor in [0, 1, 2]:
            val = total([mm(3), mm(1)], factor, True, left, 0.25)
            close("total", val.count("um"), 8000 * factor + e.stations(sides[0])[-1] / 4, 0.01)
        assert [position(v._n) for v in rope([right, left], here).places()] == park.rope(origin, sides.copy())
        outline = park.drawing(origin, sides[0] + sides[1][::-1])
        assert len(strip_crossings(left, right)) == len(p.own(outline, True))
        reason = core.unknown(3, 1, ids["P"], -1)
        assert reason >= 0 and core.why() == reason and core.why() == -1

    with closing(Map.of_rows(PARK.schema, rows)), closing(Judge(PARK.schema, PARK.rule("post.pair"))) as judge:
        ids = dict(zip(posts, core.things(3), strict=True))
        core.rule_texts(judge.number)
        core.judge_begin(judge.number, ids["P"])
        core.judge_at(judge.number, ids["P"], 0)
        reference = {k: park.drawing(origin, [v]) for k, v in posts.items()}
        for radius in [-1, 0, 110, 111, 110574, 110575, 2000000]:
            for by_place in [True, False]:
                point = core.place_on(ids["P"], 0)
                for search in (
                    [core.near_place, core.near_place_if_covered, core.near_place_drawn]
                    if by_place
                    else [core.near_thing, core.near_thing_if_covered, core.near_thing_drawn]
                ):
                    actual = entries(search(point if by_place else ids["P"], handles(3), radius))
                    wanted = p.nearby(None if by_place else "P", reference["P"], reference, Q(radius))
                    assert actual == [ids[k] for k in wanted], (radius, actual, wanted)


def text_tests() -> None:
    """Compare both pattern encodings with Python on plain UTF-8 bytes."""
    notices = Use(Path("tests/notices"))
    edge = "🦆" * 1023 + "SLOW"
    texts = [
        "",
        "SLOW",
        "slow",
        "SLOWER",
        "GO SLOW",
        "GO SLOW HERE",
        "é",
        "e\u0301",
        "🦆",
        "é🦆é",
        ".*",
        "a\0b",
        edge,
        edge + "!",
        "a" * 4095 + "b",
        "a" * 2047 + "b",
    ]
    rows = [dict(id=str(i), geometry=[i, 0], words=text) for i, text in enumerate(texts)]
    cases = gaps = 0
    with (
        closing(Map.of_rows(notices.schema, dict(crs=CRS, notice=rows))) as on,
        closing(Judge(notices.schema, notices.rule("notice.match"))) as judge,
    ):
        assert not on.findings
        core.rule_texts(judge.number)
        labels = dict(zip(core.things(0), (s.encode() for s in texts), strict=True))
        for subject, text in labels.items():
            for other, part in labels.items():
                over = max(len(text), len(part)) > 4096
                for test, expected in (
                    (core.text_contains, part in text),
                    (core.text_starts_with, text.startswith(part)),
                    (core.text_ends_with, text.endswith(part)),
                ):
                    for literal in (False, True):
                        assert core.judge_begin(judge.number, subject) == 1
                        assert core.judge_at(judge.number, subject, 0) == -1
                        pattern = (0, handles(*part)) if literal else (core.text_of(other, 1), -1)
                        try:
                            got = test(core.text_of(subject, 1), *pattern)
                        except ValueError as blocked:
                            assert over and str(blocked) == "blocked map read"
                            gaps += 1
                        else:
                            assert not over and got == expected, (test, subject, other, literal)
                        assert core.read_status() == int(over)
                        # Even an attempted pass after a blocked read must leave a gap.
                        assert core.judge_measured(judge.number, 0, -1) == (2 if over else 0)
                        cases += 1
        result, _ = judge.said()
        assert len(result.gaps) == gaps and all(g["reason"] == "cannot_measure" for g in result.gaps)
    print(f"Checked {cases} substring, prefix and suffix tests against UTF-8 bytes")


def incoming_links() -> None:
    dice = Random(481)
    posts = "PQR"
    cases = 256
    for case in range(cases):
        names = list("ABCDEFGHIJKL")
        dice.shuffle(names)
        rows: dict[str, Any] = dict(crs=CRS, post=[dict(id=k, geometry=(i, 0)) for i, k in enumerate(posts)])
        # Supply tables in the opposite order to their concrete kind numbers.
        for table in ("slide", "net"):
            rows[table] = [
                dict(id=names.pop(), geometry=[(i, 0), (i, 100)], posts=dice.choices(posts, k=dice.randint(1, 6)))
                for i in range(dice.randrange(7))
            ]

        wanted: dict[str, list[str]] = {k: [] for k in posts}
        for frame in rows["net"] + rows["slide"]:
            for key in frame["posts"]:
                wanted[key].append(frame["id"])
        with closing(Map.of_rows(PARK.schema, rows)) as on:
            assert not on.findings, on.findings
            for key, number in zip(posts, core.things(3), strict=True):
                core.begin(number, -1)
                post = Post(number)
                actual = [frame.id for frame in incoming(post, Post.carries)]
                assert actual == wanted[key], (case, key, rows, actual, wanted[key])
                assert [frame.id for frame in post.carries] == sorted(set(wanted[key])), (case, key, rows)
    print(f"Incoming links and distinct sources agree with plain lists on {cases} random parks")


def incomplete() -> None:
    for heights in ([0, 0], [None, 77], [77, None], [None, None]):
        rows = dict(crs=CRS, chute=[dict(id="C", geometry=[[i * 100, 0, z] for i, z in enumerate(heights)])])
        with closing(Map.of_rows(PARK.schema, rows)):
            (line,) = core.things(5)
            core.begin(line, -1)
            h = core.geometry_of(line, 11, 2)
            assert core.position_count(line) == 2
            profile = core.along_open(2, handles(line), -1)
            for i, z in enumerate(heights):
                spot = core.place_on(line, i)
                assert core.knows_height(h, spot) == (z is not None)
                reading = core.along_read(profile, 2, i * core.along_stat(profile, 4, 0))
                if z is None:
                    assert reading < 0
                else:
                    assert core.reading_length(reading, 0) == z * 1000
            if None in heights:
                assert math.isnan(core.along_stat(profile, 0, 0))
            else:
                assert core.along_stat(profile, 2, 0) == 0
                assert core.along_stat(profile, 2, 1) == 1
            core.along_budget(7)
            assert core.along_open(0, handles(line), handles(line)) < 0 and core.along_steps() == 8
            assert core.along_open(2, handles(), -1) < 0
            made = core.line_new()
            assert core.position_count(made) == 0 and math.isnan(core.line_length(made))


def charges() -> None:
    # Each field has one straight piece. Nearest examines one opposite
    # edge, without internal boxes or a merge. Count from the contract.
    rows = dict(crs=CRS, chute=[dict(id=k, geometry=[[0, y, 0], [100, y, 20]]) for k, y in zip("AB", [0, 100])])
    with closing(Map.of_rows(PARK.schema, rows)):
        a, b = core.things(5)
        for field in range(4):
            core.begin(a, -1)
            left, right = handles(a), handles(b)
            count = 1 if field == 2 else 2
            cost = count * (16 + 2 * 128) + (96 if field == 3 else 0)
            for limit in (0, cost - 1, cost):
                assert core.along_budget(limit) == 0
                h = core.along_open(field, left, right)
                assert (h >= 0) == (limit >= cost)
                assert core.along_steps() == min(cost, limit + 1)
            assert core.along_open(field, left, right) == h and core.along_steps() == count * 16
            spot = core.along_read(h, 2, 0)
            assert spot >= 0 and core.along_steps() == 0
            assert core.along_read(h, 0, 0) >= 0 and core.along_steps() == 160
            assert core.along_read(h, 1, 0) >= 0 and core.along_steps() == 0
            assert core.along_stat(h, 2, 1) >= 0 and core.along_steps() == 80
            assert core.along_walk(h) >= 0 and core.along_steps() == 80
            if field in (1, 2):
                width = core.along_stat(h, 4, 0) / 2
                core.along_budget(159)
                assert core.along_change(h, width) == -1 and core.along_steps() == 160
                core.along_budget(160)
                change = core.along_change(h, width)
                assert change >= 0 and core.along_steps() == 160
                assert core.along_stat(change, 0, 0) == (10000 if field == 2 else 0)
            else:
                assert core.along_change(h, 1) == -1 and core.why() == -1
            pin = core.reading_place(spot, 0)
            view = core.geometry_of(a, 11, 2)
            core.begin(b, -1)
            assert math.isnan(core.reading_length(spot, 0))
            assert core.along_read(h, 2, 0) < 0
            assert core.place_thing(pin) < 0
            assert core.list_count(left) < 0
            try:
                core.geometry_vertex(view, 0)
            except ValueError as error:
                assert "expired geometry" in str(error)
            else:
                raise AssertionError("previous geometry still readable")


def inventory() -> None:
    # A new callable word needs an accuracy entry before it ships.
    declarations = (
        Path("engine/src/session.rs")
        .read_text()
        .split("macro_rules! each_word", 1)[1]
        .split("macro_rules! each_call", 1)[0]
    )
    words = set(re.findall(r"^ +([a-z_0-9]+)\(", declarations, re.MULTILINE))
    assert words
    measures = r"^\[measure\.(\w+)\]$"
    park_names = set(re.findall(measures, Path("tests/park/schema.toml").read_text(), re.MULTILINE))
    assert park_names == set(MEASURES)
    assert set(re.findall(measures, Path("schema/src/engine.toml").read_text(), re.MULTILINE)) <= words
    table = Path("bench/wrong-passes.md").read_text()
    entries = {
        word
        for line in table.splitlines()
        if line.startswith("| ")
        for word in re.findall(r"`(\w+)`", line.split("|")[1])
    }
    assert not (words | park_names) - entries, (words | park_names) - entries
    print(f"Inventory covers {len(words)} imports and {len(park_names)} park measures")


def check() -> None:
    inventory()
    quantities()
    measurements()
    text_tests()
    incoming_links()
    incomplete()
    charges()
    print("Links, ties, lists, missing samples and park measurements agree")
