"""Compare the public words with independent geometry on the submitted rows."""

import json
import math
from decimal import Decimal as D
from fractions import Fraction as Q
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map

from . import earth as e
from . import plane as p
from . import profiles as f

PARK = Use(Path("tests/park"))
CRS = "OGC:CRS84"


def close(word: str, got: float, expected: D | None, error: float = 0.0001) -> None:
    assert expected is not None
    assert math.isclose(got, float(expected), abs_tol=error, rel_tol=2e-11), (word, got, expected)


def handles(*items: int) -> int:
    h = core.list_new()
    for i, item in enumerate(items, 1):
        assert core.list_add(h, item) == i
    return h


def entries(h: int) -> list[int]:
    assert h >= 0 and core.list_count(h) >= 0
    return [int(core.list_at(h, i)) for i in range(core.list_count(h))]


def position(pin: int) -> e.Row:
    assert pin >= 0
    return int(core.place_lon_ndeg(pin)), int(core.place_lat_ndeg(pin))


def check_profiles(a: int, b: int, left: f.Bank, right: f.Bank) -> None:
    for field in range(4):
        core.along_budget(10000000)
        h = core.along_open(field, handles(a), handles(b))
        assert h >= 0 and core.along_steps() > 0
        spans = f.profile(field, left, right)
        total = spans[-1].end
        limit = D(1500000)
        for section, start, end in [
            (h, D(0), total),
            (core.along_slice(h, 2, float(total / 5), float(total * 4 / 5)), total / 5, total * 4 / 5),
        ]:
            ref = f.summary(spans, limit, start, end)
            for how, name in enumerate(["low", "high"]):
                r = core.along_read(section, how, 0)
                close(f"{field} {name}", core.reading_length(r, 0), ref[name][1], 0.01)
                assert core.place_thing(core.reading_place(r, 0)) == a
                assert core.place_thing(core.reading_place(r, 1)) == (a if field == 2 else b)
            for how, name in [(0, "mean"), (1, "rate"), (2, "share"), (4, "length")]:
                close(
                    f"{field} {name}",
                    core.along_stat(section, how, float(limit)),
                    ref[name],
                    1e-8 if how in (1, 2) else 0.01,
                )
            x = (end - start) * D("0.376")
            span = next(s for s in spans if s.end >= x + start)
            u = span.at(x + start)
            sample = core.along_read(section, 2, float(x))
            close("spot", core.reading_length(sample, 0), span.poly.value(u), 0.01)
            close("station", core.reading_length(sample, 1), x + start, 0.01)
            close(
                "slope",
                core.along_stat(section, 3, float(x)),
                span.poly.slope(u, False) / (span.end - span.start),
                1e-8,
            )
            walk = entries(core.along_walk(section))
            stations = [core.reading_length(r, 1) for r in walk]
            assert stations == sorted(stations)
            for at, value in ref["walk"]:
                assert any(
                    abs(core.reading_length(r, 1) - float(at)) < 0.01
                    and abs(core.reading_length(r, 0) - float(value)) < 0.01
                    for r in walk
                ), (field, at, value, stations)
        assert core.along_slice(h, 0, float(total) + 2, 0) < 0
        assert core.along_slice(h, 3, float(total) + 2, 0) >= 0
        assert core.along_slice(h, 1, float(total), 0) < 0


def test_case(x: list[e.Row], y: list[e.Row], ring: list[e.Row], profiles: bool = False) -> tuple[bool, ...]:
    def chute(name: str, line: list[e.Row]) -> dict[str, Any]:
        return {"id": name, "geometry": [[*r, (r[0] + r[1]) % 1109] for r in line]}

    rows: dict[str, Any] = {
        "crs": CRS,
        "chute": [chute("A", x), chute("B", y)],
        "pit": [{"id": "T", "geometry": {"shell": ring}}],
    }
    on = Map.of_rows(PARK.schema, rows)
    try:
        assert not on.findings, on.findings
        a, b = core.things(5)
        (pit,) = core.things(4)
        core.begin(a, -1)

        def plane(origin: e.Row, line: list[e.Row]) -> p.Line:
            return p.points([e.project(origin, pt) for pt in line])

        left, right, border = map(lambda line: plane(x[0], line), [x, y, ring])
        area = plane(ring[0], ring)
        view = core.geometry_of(a, 11, 2)
        patch = core.geometry_of(pit, 9, 4)
        marks = e.stations(x)
        pin = core.place_on(b, 0)
        for i, v in enumerate(x):
            here = core.geometry_vertex(view, i)
            assert position(here) == v and core.knows_height(view, here) == 1
            assert core.vertex_height(here, 2) == rows["chute"][0]["geometry"][i][2] * 1000
            close("length_before", core.length_before(a, here), marks[i], 0.01)
        for h in (core.geometry_length(view), core.line_length(a)):
            close("length", h, marks[-1], 0.01)
        assert position(core.place_along(a, core.line_length(a))) == x[-1]
        assert core.place_along(a, -2) == -2
        offset = marks[-1] * D("0.372")
        at = e.along(x, offset)
        assert at is not None
        i, u = at
        spot = core.place_along(a, float(offset))
        z = [q[2] * 1000 for q in rows["chute"][0]["geometry"]]
        close("height", core.geometry_height(view, spot), e.height(z, i, u), 0.1)
        close("prefix", core.length_before(a, spot), offset, 0.02)
        start = core.place_on(a, 0)
        distance = p.decimal(p.sq(left[0], right[0])).sqrt()
        close("place_distance", core.place_distance(start, pin), distance)
        close("left_of", core.left_of(start, core.place_on(a, -1), pin), p.side(left[0], left[-1], right[0]))
        angle = e.bearing(x[0], y[0])
        if angle is not None:
            close("bearing", core.direction_deg(start, pin), angle, 1e-10)
            close("turn", core.turn_deg(float(angle), 90), e.turn(angle, D(90)), 1e-10)
        close("heading", core.line_direction_deg(a, start), e.heading(x, 0, x[0]), 1e-10)
        distance = p.decimal(p.distance2(left, right)).sqrt()
        close("thing_distance", core.thing_distance(a, b), distance)
        d, j, t = p.nearest(right[0], left)
        close("point to line", core.distance_to_thing(pin, a), p.decimal(d).sqrt())
        nearest = core.line_nearest(a, pin)
        close(
            "nearest station", core.length_before(a, nearest), marks[j] + (marks[j + 1] - marks[j]) * p.decimal(t), 0.01
        )
        close("border", core.border_distance(pit, pin), p.decimal(p.nearest(right[0], border, True)[0]).sqrt())
        assert core.place_thing(core.border_nearest(pit, pin)) == pit
        inside = p.holds(area, plane(ring[0], y)[0])
        assert core.geometry_holds(patch, pin) == core.area_holds(pit, pin) == inside
        size = p.decimal(p.area(area)) / 10**12
        close("area", core.area_size(pit), size, 1e-10)
        close("named area", core.geometry_size(patch), size, 1e-10)
        hits = p.contacts(left, right)
        actual = entries(core.crossings(a, b))
        assert len(actual) == len(hits), ("crossings", hits, actual)
        for place, (j, t) in zip(actual, hits):
            prefix = marks[j]
            if t:
                prefix += p.decimal(t) * (marks[j + 1] - marks[j])
            close("crossing station", core.length_before(a, place), prefix, 0.01)
        selves = entries(core.own_crossings(a))
        assert len(selves) == len(p.own(left)), ("own", selves, p.own(left))
        assert len(entries(core.crossings(a, pit))) == len(p.contacts(left, border, False, True))
        made = core.line_new()
        for i, h in enumerate(
            [
                *(core.place_on(a, k) for k in range(len(x))),
                *(core.place_on(b, k) for k in reversed(range(len(y)))),
                start,
            ],
            1,
        ):
            assert core.line_add(made, h) == i
        faults = entries(core.own_crossings(made))
        assert len(faults) == len(p.own(left + right[::-1], True)), ("strip", left, right, faults)
        if profiles:
            banks = [[(tuple(v[:2]), v[2] * 1000) for v in row["geometry"]] for row in rows["chute"]]
            check_profiles(a, b, *banks)
        return len(hits) > 0, len(selves) > 0, inside, len(faults) > 0, distance < 1000000, size < 4
    except Exception:
        print(json.dumps(rows), flush=True)
        raise
    finally:
        on.close()


def cases(long: bool) -> None:
    for i in range(360 if long else 12):
        origin = ((i * 137 % 360 - 180) * 10**9, (i * 101 % 179 - 89) * 10**9)
        if i < 4:
            origin = [(0, 0), (-180000000000, 0), (0, 90000000000), (0, -90000000000)][i]

        def draw(xy: list[tuple[int, int]], at: e.Row = origin, turn: int = i) -> list[e.Row]:
            return [e.draw(at, turn, x, y) for x, y in xy]

        step = 111 * (1 + i % 3)
        x = draw([(0, 0), (4000000, 0), (8000000, 1000000)])
        y = draw([(1000000, -2000000), (3000000, step), (5000000, -step), (6000000, 3000000)])
        ring = draw([(-1000000, -3000000), (7000000, -3000000), (7000000, 2000000), (2000000, 2000000)])

        # Choose integer rows before calling the engine. Within 10 nm
        # of a plane half-step binary and decimal can choose adjacent
        # grids. Exercise those separately against the projection bound.
        def stable(pt: e.Row, origins: list[e.Row]) -> e.Row:
            for n in range(50):
                candidate = (
                    (pt[0] + n * (1001 if abs(pt[1]) > 89900000000 else 1) + 180000000000) % 360000000000
                    - 180000000000,
                    pt[1] + n,
                )
                if all(not e.ambiguous(o, candidate) and not e.ambiguous(candidate, o) for o in origins):
                    return candidate
            raise AssertionError(pt)

        x[-1] = stable(x[-1], [x[0]])
        origins = [x[0], x[-1]]
        y = [stable(pt, origins) for pt in y]
        x[1] = stable(x[1], origins)
        ring[0] = stable(ring[0], origins + y[:1])
        ring[-1] = stable(ring[-1], origins + ring[:1] + y[:1])
        ring[1:3] = [stable(pt, origins + [ring[0], ring[-1]]) for pt in ring[1:3]]
        result = test_case(x, y, ring, i % 4 == 0)
        # Reversal changes walking direction, never the topology of these wide crossings.
        assert result == test_case(x[::-1], y, ring[::-1])
        assert result == test_case(x[:1] + x, y, ring)
        test_case(
            [stable(v, [x[0]]) for v in draw([(0, 0), (10000000, 0), (2000000, step)])],
            [stable(v, [x[0]]) for v in draw([(0, step), (9000000, 2 * step)])],
            [ring[j] for j in (0, 2, 3, 1)],
        )
    print("Grid, topology and profiles agree")


def projection_cases(long: bool) -> None:
    """Check the unscreened half-grid cases, long chords and tiny east steps."""
    near_tie = 0
    for i in range(360 if long else 16):
        origin = ((137 * i % 360 - 180) * 10**9, (79 * i % 179 - 89) * 10**9)
        if i in (1, 2):
            origin = (0, (-1) ** i * 89999999999)
        route = [origin, (origin[0] + 1, origin[1])]
        route.extend(e.draw(origin, i, 19000000000 - 83 * j, j * 52000) for j in range(10))
        rows = {"crs": CRS, "slide": [{"id": "S", "geometry": route}]}
        on = Map.of_rows(PARK.schema, rows)
        try:
            (line,) = core.things(2)
            core.begin(line, -1)
            first = core.place_on(line, 0)
            for j, pt in enumerate(route):
                near_tie += int(e.ambiguous(origin, pt))
                # One point at plane origin: half a step on each axis,
                # plus 10 nm for floating conversion on this sample.
                distance = core.place_distance(first, core.place_on(line, j))
                exact = e.norm(e.coordinates(origin, pt))
                assert abs(distance - float(exact)) < 0.718, (pt, exact, distance)
            close("long chords", core.line_length(line), e.stations(route)[-1], 0.06)
            t = e.chord(route[1], route[2]) / 2 + e.chord(*route[:2])
            middle = e.grid(e.blend(e.space(route[1]), e.space(route[2]), D("0.5")))
            actual = position(core.place_along(line, float(t)))
            assert e.chord(middle, actual) < 113
        finally:
            on.close()
    print(f"Projection checked including {near_tie} points near half steps")


def long_lines(n: int) -> None:
    line = [(i * 1000, 0) for i in range(n)]
    across = [(n * 500, -1000), (n * 500, 1000)]
    rows = {"crs": CRS, "slide": [{"id": "L", "geometry": line}, {"id": "T", "geometry": across}]}
    on = Map.of_rows(PARK.schema, rows)
    try:
        a, b = core.things(2)
        core.begin(a, -1)
        assert not entries(core.own_crossings(a))
        assert len(entries(core.crossings(a, b))) == 1
        assert core.thing_distance(a, b) == 0
        assert position(core.place_along(a, core.line_length(a))) == line[-1]
        close("long chain", core.line_length(a), e.stations(line)[-1], n * 0.01)
        # One orientation on the equator: doubling or dropping collinear
        # vertices must leave this transverse intersection in place.
        assert p.contacts(p.points(line), p.points(across)) == [(n // 2, Q(0))]
        assert len(p.contacts(p.points([line[0], line[-1]]), p.points(across))) == 1
    finally:
        on.close()
