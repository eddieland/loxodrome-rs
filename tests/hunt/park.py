"""Verdict reference for the invented parks. All limits in the park's named units."""

from collections import Counter
from decimal import Decimal as D
from fractions import Fraction as Q
from itertools import pairwise, product
from typing import Any

from . import earth as e
from . import plane as p

Rows = dict[str, Any]
Answers = Counter[tuple[Any, ...]]


def drawing(at: e.Row, line: list[e.Row]) -> p.Line:
    return p.points([e.project(at, pt) for pt in line])


def mm(value: D) -> int:
    return e.whole(value / 1000)


def rope(origin: e.Row, frames: list[list[e.Row]]) -> list[e.Row]:
    path = [origin]
    while frames:
        options = []
        for i, frame in enumerate(frames):

            def key(pt: e.Row) -> tuple[D, D]:
                direction = e.bearing(origin, pt)
                return D(-1) if direction is None else direction, e.norm(tuple(map(D, e.project(origin, pt))))

            route = list(map(key, frame))
            for flip in (False, True):
                a, b = drawing(origin, [path[-1], frame[-int(flip)]])
                options.append((p.sq(a, b), -e.stations(frame)[-1], route, flip, i))
        *_, flip, i = min(options)
        frame = frames.pop(i)
        path.extend(frame[::-1] if flip else frame)
    return path


def expect(answers: Answers, key: str, failed: bool | None, value: int | None = None) -> None:
    wanted = "gap" if failed is None else "finding" if failed else "pass"
    got = [item for item in answers.elements() if item[1] == key]
    assert got and all(item[0] == wanted for item in got), (key, wanted, got, value)
    if failed and value is not None:
        assert all(item[2] == value for item in got), (key, value, got)


def outcomes(flags: list[bool]) -> bool | None:
    return all(flags) if all(flags) or not any(flags) else None


def pin(line: list[e.Row], i: int, fraction: Q | D) -> e.Row:
    if fraction == 0:
        return line[i]
    t = fraction if isinstance(fraction, D) else p.decimal(fraction)
    return e.grid(e.blend(e.space(line[i]), e.space(line[i + 1]), t))


def check(rows: Rows, answers: Answers) -> None:
    """Check every comparison below, including those hidden on a normal run."""
    slides = {s["id"]: list(map(tuple, s["geometry"])) for s in rows["slide"]}
    for c in rows["chute"]:
        name = c["id"]
        line = [(v[0], v[1]) for v in c["geometry"]]
        z = [v[2] for v in c["geometry"]]
        at = line[0]
        xy = drawing(at, line)
        turns = len(p.own(xy))
        for word in ["chute.turns", "hunt.turns"]:
            expect(answers, word + "/" + name, turns > 0, turns)
        targets = {k: drawing(at, v) for k, v in slides.items()}
        hits = sum(len(p.contacts(xy, v)) for v in targets.values())
        expect(answers, "hunt.hits/" + name, hits > 1, hits)
        count = len(p.nearby(None, xy[:1], targets, Q(1411)))
        expect(answers, "hunt.count/" + name, count > 0, count)
        length = e.stations(line)[-1]
        arg = length / 10**6 - 1
        if arg <= 0:
            expect(answers, "hunt.math/" + name, None)
        else:
            value = round(arg.ln() / 2)
            expect(answers, "hunt.math/" + name, value > 0, value)
        for sid, target in targets.items():
            contacts = p.contacts(xy, target)
            events = [a for a in answers.elements() if a[1].startswith(f"chute.surveys/{name}@{sid}#")]
            assert len(events) == len(contacts) and all(a[0] == "pass" for a in events), (contacts, events)
        bare = 0
        posts_xy = drawing(at, [tuple(post["geometry"]) for post in rows["post"]])
        for mark in range(0, int(length + 100) + 1, 10**6):
            where = e.along(line, D(mark))
            here = line[-1] if where is None else pin(line, *where)
            loc = drawing(at, [here])[0]
            bare += int(all(p.sq(loc, v) > 10**12 for v in posts_xy))
        expect(answers, "chute.bare/" + name, bare > 5, bare)
        # These surveys have two vertices, hence no swing or return.
        shell = list(map(tuple, rows["pit"][0]["geometry"]["shell"]))
        pit_xy = drawing(at, shell)
        enters = p.contacts(xy, pit_xy, False, True)
        if enters:
            i, t = enters[0]
            u = D(i) + p.decimal(t)
        else:
            _, j, t = p.nearest(xy[-1], pit_xy, True)
            edge = pin(shell + shell[:1], j, t)
            u = p.decimal(p.nearest(drawing(at, [edge])[0], xy)[2])
        after = e.along(line, u * length + 10**6)
        v = D(1) if after is None else D(after[0]) + after[1]
        loss = e.whole((v - u) * (z[0] - z[-1]))
        expect(answers, "chute.enters/" + name, loss > 800, loss)
        if mm(length) >= 1000:
            flags = [([c[k]] if k in c else [False, True]) for k in ("staffed", "has_rail")]
            fails = [z[0] > 2000 or z[-1] > (450 if any(choice) else 300) for choice in product(*flags)]
            expect(answers, "chute.run/" + name, outcomes(fails))
        if not c["is_wet"]:
            grade = round((z[0] - z[-1]) * D(10**6) / length)
            expect(answers, "chute.grade/" + name, grade > 500, grade)
        slopes = [
            round(D(abs(h - j)) * 10**6 / max(D(1000), p.decimal(p.sq(a, b)).sqrt()))
            for (h, j), (a, b) in zip(pairwise(z), pairwise(xy))
        ]
        expect(answers, "chute.steep/" + name, max(slopes) > 700, max(slopes))
        drop = max(a - b for a, b in pairwise(z))
        if drop > 0:
            value = drop - (rows["pit"][0]["depth"] or 0)
            expect(answers, "chute.drops/" + name, value > 1500, value)
        direction = e.bearing(line[0], line[-1])
        if direction is not None:
            final = e.heading(line, len(line) - 1, line[-1])
            assert final is not None
            value = e.whole(max(abs(e.turn(D(0), x)) for x in (direction, final)))
            expect(answers, "chute.shade/" + name, value > 120, value)
    for pit in rows["pit"]:
        vertices = list(map(tuple, pit["geometry"]["shell"]))
        ring = drawing(vertices[0], vertices)
        size = round(p.area(ring) / 10**10)
        expect(answers, "pit.size/" + pit["id"], size < 400, size)
        width = mm(max(p.decimal(p.sq(a, b)).sqrt() for a, b in p.edges(ring, True)))
        expect(answers, "pit.sides/" + pit["id"], width > 3000, width)
        for c in rows["chute"]:
            lon, lat, h = c["geometry"][-1]
            if p.holds(ring, drawing(vertices[0], [(lon, lat)])[0]) and pit["depth"] is not None:
                height = max(0, h * (1 + int(c["is_wet"])) - pit["depth"])
                expect(answers, "chute.ends/" + c["id"], height > 300, height)
    posts = {r["id"]: r for r in rows["post"]}
    for s in rows["slide"]:
        name = s["id"]
        links = s["posts"]
        expect(answers, "frame.posts/" + name, len(links) > 2, len(links))
        expect(answers, "frame.sheet/" + name, len(links) < 1, len(links))
        frame = slides[name]
        length = e.stations(frame)[-1]
        twice = all(posts[post]["age_group"] == "toddlers" for post in links)
        total = e.whole(D(300) * (3 - len(links)) * (2 if twice else 1) + length / 2000)
        expect(answers, "slide.total/" + name, total > 1500, total)
        expect(answers, "slide.late/" + name, True, 2220)
        gaps = [
            p.nearest(vertex, drawing(frame[0], other))[0]
            for key, other in slides.items()
            if key != name
            for vertex in drawing(frame[0], frame)
        ]
        worst = mm(p.decimal(max(gaps)).sqrt())
        expect(answers, "slide.gap/" + name, worst > 1000, worst)
        for post in set(links):
            origin = frame[0]
            point = drawing(origin, [posts[post]["geometry"]])
            distance = mm(p.decimal(p.distance2(point, drawing(origin, frame))).sqrt())
            expect(answers, f"post.near/{name}/{post}", distance > 500, distance)
            expect(answers, f"slide.offset/{name}@{post}", distance > 1000, distance)
    for name, post in posts.items():
        origin = post["geometry"]
        carried = [s for s in rows["slide"] if name in s["posts"]]
        load = sum(s["age_group"] != "all" for s in carried)
        expect(answers, "post.load/" + name, load >= 2, load)
        expect(answers, "post.depth/" + name, False)
        if carried:
            walk = rope(origin, [slides[s["id"]] for s in carried])
            required = e.whole(e.stations(walk)[-1] / 10**6)
            expect(answers, "post.rope/" + name, required > 10, required)
        if len(carried) == 2:
            a, b = [slides[s["id"]] for s in carried]
            outline = drawing(origin, a + b[::-1])
            faults = len(p.own(outline, True))
            expect(answers, "post.strip/" + name, faults > 0, faults)
            gap = mm(p.decimal(p.distance2(drawing(a[0], a), drawing(a[0], b))).sqrt())
            expect(answers, "post.passage/" + name, gap < 1000, gap)
        for other, row in posts.items():
            if other > name:
                apart = e.norm(tuple(map(D, e.project(origin, row["geometry"]))))
                if apart <= 2000000:
                    expect(answers, f"post.pair/{name}@{other}", mm(apart) < 1000, mm(apart))
        distances = []
        for s in rows["slide"]:
            route = slides[s["id"]]
            origin_xy = p.points([(0, 0)])[0]
            squared, j, t = p.nearest(origin_xy, drawing(origin, route))
            if squared <= 4 * 10**12:
                loc_xy = drawing(origin, [pin(route, j, t)])
                pits = sum(
                    p.distance2(loc_xy, drawing(origin, list(map(tuple, pit["geometry"]["shell"]))), False, True)
                    <= 10**12
                    for pit in rows["pit"]
                )
                expect(answers, f"post.apron/{name}@{s['id']}", pits > 0, pits)
            if name not in s["posts"]:
                d = p.decimal(p.distance2(p.points([(0, 0)]), drawing(origin, slides[s["id"]]))).sqrt()
                if d <= 2100000:
                    expect(answers, f"post.room/{name}@{s['id']}", mm(d) < 1500, mm(d))
                distances.append(d)
        if any(
            e.norm(tuple(map(D, e.project(origin, q["geometry"])))) <= 300000 for k, q in posts.items() if k != name
        ):
            expect(answers, "post.clear/" + name, True, 0)
        elif distances and min(distances) <= 2000000:
            val = mm(min(distances))
            expect(answers, "post.clear/" + name, val < 1500, val)
