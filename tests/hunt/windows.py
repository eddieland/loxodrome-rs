"""Independent complete-table, survey and radius checks."""

from contextlib import closing
from fractions import Fraction as Q
from itertools import pairwise
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.run import Judge, Map

from . import earth as e
from . import plane as p
from .check import CRS, PARK, entries, handles


def membership(shell: list[e.Row], at: e.Row) -> bool:
    if e.chord(at, shell[0]) > 1_200_000_000_000:
        return False
    vertices = p.points([e.project(shell[0], v, True) for v in [*shell, at]])
    return p.holds(vertices[:-1], vertices[-1])


def arc(at: e.Row, a: e.Row, b: e.Row) -> p.Line:
    # Uniform angular steps on the stretched unit sphere. For local
    # examples use a single segment under the half-micrometre bow rule.
    if e.chord(a, b) < 50_000_000:
        return p.points([e.project(at, a), e.project(at, b)])
    start, end = [tuple(v / r for v, r in zip(e.space(pt), e.AXES)) for pt in [a, b]]
    angle = 2 * e.angle(e.norm(e.sub(start, end)), e.norm(tuple(x + y for x, y in zip(start, end))))
    count = int(e.chord(a, b) / 100_000_000) + 1
    east, north, _ = e.basis(at)
    coords = []
    for i in range(count + 1):
        u = e.trig(angle * i / count)[0]
        v = e.trig(angle * (count - i) / count)[0]
        vec = tuple(r * (v * x + u * y) / e.trig(angle)[0] for r, x, y in zip(e.AXES, start, end))
        delta = e.sub(vec, e.space(at))
        coords.append((e.whole(e.dot(delta, east)), e.whole(e.dot(delta, north))))
    return p.points(coords)


def covered(shell: list[e.Row], line: list[e.Row], radius: int, area: bool = False) -> bool:
    if not membership(shell, line[0]):
        return False
    if len(line) == 1 and radius == 0:
        return True
    footprint = p.points([e.project(line[0], v) for v in line])
    for a, b in pairwise(shell + shell[:1]):
        d = p.distance2(footprint, arc(line[0], a, b), area)
        # The large examples intentionally leave over a metre to spare.
        if e.chord(a, b) >= 50_000_000:
            assert abs(p.decimal(d).sqrt() - radius) > 10**6
        if d < radius * radius or (d == 0 and radius == 0):
            return False
    return True


def incoming() -> None:
    # One step moves the survey across the required disk. An absent
    # bound on the incoming links is different from a proved zero.
    for edge in (8982, 8983, 8984):
        shell = [(-20000, -20000), (edge, -20000), (edge, 20000), (-20000, 20000)]
        for radius in (None, 0, 1):
            for count in (1, 2):
                rows: dict[str, Any] = dict(
                    crs=CRS,
                    covers=dict(shell=shell),
                    post=[dict(id="P", geometry=[0, 0])],
                    slide=[
                        dict(id=str(i), geometry=[[-5000, i], [0, 0]], posts=["P", "P"], age_group=None)
                        for i in range(count)
                    ],
                    net=[],
                )
                if radius is not None:
                    rows["covers"]["incoming_m"] = {"frame.posts": radius}
                complete = radius is not None and covered(shell, [(0, 0)], radius * 1000000)
                with (
                    closing(Map.of_rows(PARK.schema, rows)) as on,
                    closing(Judge(PARK.schema, PARK.rule("post.load"))) as judge,
                ):
                    assert not on.findings
                    out = judge.all(record_passes=True)
                    assert out.passed == (["post.load/P"] if complete and count < 2 else [])
                    assert [x["reason"] for x in out.gaps] == ([] if complete else ["outside_coverage"])
                    assert [x["measured"] for x in out.findings] == ([count] if complete and count >= 2 else [])


def check(long: bool) -> None:
    footprints()
    incoming()
    for origin in [(0, 0), (-180000000000, 0), (0, 90000000000), (0, -90000000000)]:

        def point(x: int, y: int, origin: e.Row = origin) -> e.Row:
            return e.draw(origin, 0, x * 1000000, y * 1000000)

        width = 10
        shell = [point(x, y) for x, y in [(-width, -width), (width, -width), (width, width), (-width, width)]]
        for row in [origin, shell[0], point(12, 0), point(9, 0), point(0, -9)]:
            radii = {0, 999900, 1000000, 1000100, 2000000}
            probe = p.points([e.project(row, v) for v in shell])
            d = p.decimal(p.nearest((Q(0), Q(0)), probe, True)[0]).sqrt()
            if d <= 2000000:
                radii.update([int(d), int(d) + 1])
            rows = {"crs": CRS, "covers": {"shell": shell}, "post": [{"id": "P", "geometry": row}], "slide": []}
            for radius in radii:
                wanted = covered(shell, [row], radius)
                for optional in [True, False]:
                    with (
                        closing(Map.of_rows(PARK.schema, rows)),
                        closing(Judge(PARK.schema, PARK.rule("post.clear"))) as j,
                    ):
                        (post,) = core.things(3)
                        core.rule_texts(j.number)
                        core.judge_begin(j.number, post)
                        core.judge_at(j.number, post, 0)
                        search = core.near_thing_if_covered if optional else core.near_thing
                        try:
                            found = search(post, handles(2), radius)
                        except ValueError as blocked:
                            assert str(blocked) == "blocked map read" and not optional
                            found = -1
                        if wanted:
                            assert found >= 0 and entries(found) == [], (origin, row, radius, shell, found)
                        else:
                            assert found == (-2 if optional else -1), (origin, row, radius, found)
        if long:
            large = [point(x, y) for x, y in [(-10000, -10000), (10000, -10000), (10000, 10000), (-10000, 10000)]]
            for x in [0, 9996, 10000]:
                row = point(x, 0)
                data: dict[str, Any] = {
                    "crs": CRS,
                    "covers": {"shell": large},
                    "post": [{"id": "P", "geometry": row}],
                    "net": [],
                    "slide": [],
                }
                with closing(Map.of_rows(PARK.schema, data)), closing(Judge(PARK.schema, PARK.rule("post.pair"))) as j:
                    gaps = j.all(record_passes=True).gaps
                    assert (not gaps) == covered(large, [row], 2_000_000)
    print("Survey containment and closed search radii agree")


def footprints() -> None:
    """Both ends inside a window need not put the segment inside it."""
    for origin in [(0, 0), (-180000000000, 0), (0, 90000000000)]:

        def shape(points: list[tuple[int, int]], origin: e.Row = origin) -> list[e.Row]:
            return [e.draw(origin, 0, 100000 * x, 100000 * y) for x, y in points]

        # A notch cuts the edge at x=0.6 m. The post at the first
        # vertex fixes the same origin for both plane calculations.
        shell = shape([(-5, -5), (15, -5), (15, 10), (7, 10), (7, -1), (5, -1), (5, 10), (-5, 10)])
        for path in [
            [(0, 0), (10, 0)],
            [(0, 0), (0, 4)],
            [(0, 0), (-5, -5)],
            [(0, 0), (10, 0), (2, 6)],
            [(0, 0), (0, 4), (3, 2)],
        ]:
            points = shape(path)
            area = len(points) > 2
            rows: dict[str, Any] = dict(crs=CRS, covers=dict(shell=shell), post=[dict(id="P", geometry=origin)], net=[])
            rows["pit" if area else "slide"] = [dict(id="T", geometry=dict(shell=points) if area else points)]
            for radius in [0, 100000, 400000, 500200]:
                wanted = covered(shell, points, radius, area)
                with (
                    closing(Map.of_rows(PARK.schema, rows)) as on,
                    closing(Judge(PARK.schema, PARK.rule("post.apron"))) as j,
                ):
                    assert not on.findings
                    (post,) = core.things(3)
                    (target,) = core.things(4 if area else 2)
                    core.rule_texts(j.number)
                    core.judge_begin(j.number, post)
                    core.judge_at(j.number, post, 0)
                    answer = core.near_thing_if_covered(target, handles(1), radius)
                    if wanted:
                        assert answer >= 0 and not entries(answer), (origin, path, radius, answer)
                    else:
                        assert answer == -2, (origin, path, radius, answer)
