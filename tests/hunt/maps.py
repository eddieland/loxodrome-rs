"""Small synthetic surveys and changes that preserve the question."""

from collections import Counter
from copy import deepcopy
from decimal import Decimal as D
from fractions import Fraction as Q
from typing import Any

from . import earth as e
from . import exact, pairs, park, windows
from . import plane as p
from . import profiles as f
from .check import CRS, PARK
from .hosts import Answers, Hosts, hosts

Rows = dict[str, Any]


def park_map(i: int) -> Rows:
    origin = [(0, 0), (-180000000000, 0), (0, 90000000000), (0, -90000000000), (135000000000, -67000000000)][i % 5]

    def pt(x: int, y: int) -> e.Row:
        return e.draw(origin, i % 360, x, y)

    near = 111 * (i % 7 - 3)
    slide = [pt(0, 0), pt(3000000, 0)]
    other = [pt(0, 999500 + near), pt(3000000, 999500 + near)]
    if i % 4 == 1:
        other = [pt(500000, 1100000), pt(2500000, -1111000)]
    if i % 4 == 2:
        other = [pt(1000000, 0), pt(2000000, 111), pt(3000000, 2000000)]
    if i % 4 == 3:
        other = [pt(3000000, 1400000), pt(0, 1400000)]
    start, end = 2000 + i % 3 - 1, 300 + (i // 3) % 3 - 1
    chute = [[*pt(1000000, -1000000), start], [*pt(1000000, 2000000), end]]
    if i == 0:
        slide = [(0, 0), (742, 996)]
        chute = [[341, 479, 2000], [20000, 0, 300]]
    c = dict(id="C", geometry=chute, into="T", is_wet=False)
    if i % 3:
        c.update(staffed=i % 2 == 1, has_rail=False)
    return dict(
        crs=CRS,
        units={"pit": {"depth": "mm"}},
        net=[],
        # No walks were drawn. Omitting their table makes both reverse
        # kerb links incomplete on every piece and prevents Python replay.
        walk=[],
        post=[
            dict(id="P", geometry=origin, age_group=None),
            dict(id="Q", geometry=pt(-999500 + near, 0), age_group=None),
        ],
        slide=[
            dict(id=k, geometry=v, posts=["P"], corner=None, age_group=None) for k, v in zip(["A", "B"], [slide, other])
        ],
        chute=[c],
        pit=[
            dict(
                id="T",
                depth=0,
                geometry=dict(
                    shell=[
                        pt(x, y)
                        for x, y in [(0, 1000000), (2000000, 1000000), (2000000, 3000000 + near), (0, 3000000 + near)]
                    ]
                ),
            )
        ],
    )


def altered(rows: Rows) -> Rows:
    changed = deepcopy(rows)
    for table in changed.values():
        if isinstance(table, list):
            table.reverse()
            for row in table:
                row["id"] = row["id"].lower()
                if "posts" in row:
                    row["posts"] = [k.lower() for k in row["posts"]]
                if "into" in row:
                    row["into"] = row["into"].lower()
    changed["corner"] = [dict(id="unrelated", part_of=None)]
    changed["pit"].append(
        dict(id="far", depth=0, geometry=dict(shell=[[0, 40000000000], [1000, 40000000000], [0, 40000001000]]))
    )
    return changed


def lower(answers: Answers) -> Answers:
    return Counter(
        tuple(s.lower() if isinstance(s, str) else s for s in key)
        for key in answers.elements()
        if not key[1].endswith("/far")
    )


def five_meters(long: bool) -> None:
    # Keep these extra surveys out of the other rules' searches and crossings.
    cases = [
        ("fall", 60000, 0, 800, 0),
        ("rise", 60000, 0, 0, 800),
        ("level", 60000, 0, 800, 800),
        # About 2.03 and 0.81 µm short, then 0.42 µm over.
        ("short", 44913, 500, 800, 0),
        ("C", 44913, 501, 800, 0),
        ("limit", 44913, 501, 300, 0),
        ("over", 44913, 502, 800, 0),
    ]
    chutes = [dict(id=name, geometry=[[0, 0, start], [x, y, end]]) for name, x, y, start, end in cases]
    with hosts(long, [rule for rule in PARK.rules if rule.rule.id == "chute.over"]) as h:
        answers = h.compare(dict(crs=CRS, chute=chutes))
        for name, x, y, start, end in cases:
            fall = park.fall_over_five(e.chord((0, 0), (x, y)), start, end)
            park.expect(answers, "chute.over/" + name, None if fall is None else fall > 300, fall)


def spikes(long: bool) -> None:
    # Space readings about 100 mm apart so both windows can slide.
    surveys: dict[str, list[int | None]] = {
        "bump": [100, 100, 100, 100, 120, 100, 100, 100, 100],
        "hollow": [100, 100, 100, 100, 80, 100, 100, 100, 100],
        "limit": [100, 100, 100, 100, 115, 100, 100, 100, 100],
        "missing": [100, 100, 100, 100, None, 100, 100, 100, 100],
        "step": [100, 100, 100, 100, 0, 0, 0, 0, 0],
        "slope": [160, 140, 120, 100, 80, 60, 40, 20, 0],
        "bend": [120, 110, 100, 90, 80, 60, 40, 20, 0],
    }
    chutes: list[Rows] = [
        dict(id=name, geometry=[[900 * i, 0, value] for i, value in enumerate(z)]) for name, z in surveys.items()
    ]
    chutes.append(dict(id="short", geometry=[[0, 0, 100], [3000, 0, 0]]))
    # The worst centre falls between the first two survey points.
    chutes.append(dict(id="between", geometry=[[0, 0, 0], [5000, 0, 0], [6000, 0, 100]]))
    with hosts(long, [rule for rule in PARK.rules if rule.rule.id == "chute.spike"]) as h:
        answers = h.compare(dict(crs=CRS, chute=chutes))
        for chute in chutes:
            points = chute["geometry"]
            value = park.spike([(x, y) for x, y, _ in points], [z for _, _, z in points])
            park.expect(answers, "chute.spike/" + chute["id"], None if value is None else value > 15, value)


def run(long: bool) -> None:
    exact.check(long)
    exact.drawings(long)
    pairs.check(long)
    five_meters(long)
    spikes(long)
    with hosts(long) as h:
        boundaries(h)
        unresolved(h)
        bounds(h)
        transformations(h)
        for i in range(360 if long else 6):
            if long and i % 60 == 0:
                print(f"Whole maps and cuts, rotations {i} to {i + 59}", flush=True)
            rows = park_map(i)
            replayed = h.replayed
            answers = h.compare(rows)
            assert h.replayed == replayed + 1, f"Python replay skipped park rotation {i}"
            park.check(rows, answers)
            if i % 15 == 0:
                assert lower(answers) == lower(h.compare(altered(rows)))
        assert h.split_count and h.replayed
        print(f"Replayed {h.replayed} cuts as Python rule bodies")
        print(f"{h.count} whole snapshots, {h.split_count} with multiple pieces")


def limits() -> Rows:
    # Half a millimetre on both edges of a band. Put the second pair a
    # metre north of the first so that each crosses just one partner.
    rows: Rows = dict(crs=CRS, slide=[], net=[], walk=[], post=[], pit=[], chute=[])
    for name, other, y, x, z0, z1 in [
        ("A", "B", 0, 18, 73, 1743),
        ("C", "D", 9000, 17, 217, 4947),
        ("E", "F", 18000, 20, 1100, 1100),
        ("G", "H", 27000, 20, 1500, 1500),
        ("I", "J", 36000, 20, None, 1500),
        ("K", "L", 45000, 20, 0, 0),
    ]:
        a = dict(id=name, geometry=[[0, y, z0], [x, y, z1]], is_wet=True)
        if name != "E":
            a["staffed"] = False
        rows["chute"].extend([a, dict(id=other, geometry=[[10, y - 1, 0], [10, y + 1, 0]], is_wet=False)])
    return rows


def bands(rows: Rows, answers: Answers) -> None:
    for a, b in zip(rows["chute"][::2], rows["chute"][1::2]):
        start, end = a["geometry"]
        here = tuple(start[:2])
        fraction = p.contacts(
            park.drawing(here, [here, tuple(end[:2])]), park.drawing(here, [tuple(v[:2]) for v in b["geometry"]])
        )[0][1]
        who = f"{a['id']}@{b['id']}"
        events = [k for k in answers.elements() if k[1].startswith("chute.crossings/" + who + "#")]
        assert len(events) == 1
        event = events[0]
        key = "chute.band/" + who
        if start[2] is None:
            assert event[0] == "gap" and event[2] == "missing_height"
            park.expect(answers, "chute.band/" + a["id"], None)
            continue
        level = e.whole(p.decimal((1 - fraction) * start[2] + fraction * end[2]))
        park.expect(answers, event[1], level < 1500, level)
        if level == 0:
            assert all(k[1] != key for k in answers)
        else:
            flags = [a["staffed"]] if "staffed" in a else [True, False]
            choices = [1200 < level < 2800 if staffed else 1000 < level < 3000 for staffed in flags]
            park.expect(answers, key, park.outcomes(choices), level)


def paired(h: Hosts) -> None:
    for lon, lat, step, reverse in [(0, 0, 1, False), (10, 0, 1, True), (77000000000, 48000000000, 10000, False)]:
        a = [[lon, lat, 2000], [lon, lat + step, 2000]]
        b = [[lon - step, lat, 1000], [lon + step, lat, 0]]
        if reverse:
            b.reverse()
        probe = dict(
            crs=CRS,
            slide=[],
            net=[],
            walk=[],
            post=[],
            pit=[],
            chute=[
                dict(id="A", geometry=a, is_wet=True, staffed=False),
                dict(id="B", geometry=b, is_wet=False),
            ],
        )
        left: f.Bank = [((x, y), z) for x, y, z in a]
        right: f.Bank = [((x, y), z) for x, y, z in b]
        start = f.profile(1, left, right)[0].poly.c
        assert start == 1000
        park.expect(h.compare(probe), "hunt.paired/A@B", start < 1500, int(start))


def midpoints(h: Hosts) -> None:
    # Height on the first line uses the station, on the other it uses
    # the foot from the returned pin. Here one step changes the verdict.
    rows: Rows = dict(crs=CRS, slide=[], net=[], walk=[], post=[], pit=[], chute=[])
    wanted = {}
    for i, (west, east, y) in enumerate(
        [
            (9, 10, 0),
            (-1000000000, -999999999, 0),
            (179999999999, -180000000000, 0),
            (-180000000000, -179999999999, 100000),
        ]
    ):
        a = [(west, y), (east, y)]
        b = [(west, y - 1), (east, y + 1)]
        if i % 2:
            a.reverse()
        rows["chute"].extend(
            [
                dict(id=f"A{i}", geometry=[[*q, 2000] for q in a], is_wet=True, staffed=False),
                dict(id=f"B{i}", geometry=[[*q, z] for q, z in zip(b, [0, 1000])], is_wet=False),
            ]
        )
        target = park.drawing(a[0], b)
        assert p.contacts(park.drawing(a[0], a), target) == [(0, Q(1, 2))]
        pin = park.pin(a, 0, Q(1, 2))
        _, _, t = p.nearest(park.drawing(a[0], [pin])[0], target)
        gap = e.whole(p.decimal(2000 - 1000 * t))
        wanted[f"chute.crossings/A{i}@B{i}#0:{pin[0]}:{pin[1]}"] = gap
    assert set(wanted.values()) == {1400, 1600}
    answers = h.compare(rows)
    for key, gap in wanted.items():
        park.expect(answers, key, gap < 1500, gap)


def boundaries(h: Hosts) -> None:
    paired(h)
    midpoints(h)
    ramps = dict(
        crs=CRS,
        slide=[],
        net=[],
        walk=[],
        post=[],
        pit=[],
        chute=[
            dict(id=name, geometry=[[0, 0, 0], [length, 0, z]], is_wet=False, staffed=False)
            for name, length, z in [("A", 5, 2001), ("B", 7, 5999)]
        ],
    )
    means = h.compare(ramps)
    for key, z in [("A", 2001), ("B", 5999)]:
        level = e.whole(p.decimal(Q(z, 2)))
        park.expect(means, f"hunt.mean/{key}", level > 1000, level)
    for side, gap in [
        ([(-2704286, -3614935), (2691036, 3627310)], 1000500),
        ([(-1357330, -1806905), (1343651, 1818674)], 999500),
    ]:
        rows = park_map(5)
        rows["chute"] = []
        a = [(0, 0), (742, 996)]
        for frame, line in zip(rows["slide"], (a, side)):
            frame["geometry"] = line
        answers = h.compare(rows)
        # Both endpoints and the midpoint have the same squared gap.
        # Squared distance to one segment is convex, hence constant here.
        right = park.drawing(a[0], side)
        x, tip = park.drawing(a[0], a)
        assert all(p.nearest(v, right)[0] == gap**2 for v in (x, tip, p.part(x, tip, Q(1, 2))))
        park.expect(answers, "hunt.below/A@B", gap >= 1000500, 0)
        park.expect(answers, "post.passage/P", False)
    y = 60000020000
    for a, b, count in [
        ([(0, y + 10000), (-40000, y)], [(-30000, y), (-50000, y)], 1),
        ([(40000, y + 10000), (20000, y - 10000), (0, y + 10000)], [(40000, y - 20000), (10000, y)], 1),
    ]:
        # A missed touch hides a required height survey. An invented
        # second crossing exceeds the generated count limit.
        probe = dict(
            crs=CRS,
            slide=[dict(id="S", geometry=b)],
            net=[],
            walk=[],
            post=[],
            pit=[],
            chute=[dict(id="C", geometry=[[*q, None] for q in a], is_wet=False)],
        )
        result = h.compare(probe)
        expected = p.contacts(park.drawing(a[0], a), park.drawing(a[0], b))
        assert len(expected) == count
        park.expect(result, "hunt.hits/C", count > 1, count)
        findings = [k for k in result.elements() if k[1].startswith("chute.surveys/C@S#")]
        assert len(findings) == count and all(k[0] == "finding" and k[2] == 1 for k in findings)
    rows = limits()
    bands(rows, h.compare(rows))
    drawn: list[Any] = [
        dict(id="A", geometry=[[0, 0, 0], [10, 0, 3450]], is_wet=True, staffed=False),
        dict(id="B", geometry=[[4, -1, 0], [5, 3, 0], [4, -2, 0]], is_wet=False),
    ]
    rows["chute"] = drawn
    both = h.compare(rows)
    # Both stations land on the same nanodegree. Only the second clears 1500 mm.
    line, other = [[tuple(v[:2]) for v in c["geometry"]] for c in drawn]
    hits = p.contacts(park.drawing(line[0], line), park.drawing(line[0], other))
    levels = [e.whole(p.decimal(3450 * t)) for _, t in hits]
    assert levels[0] < 1500 <= levels[1]
    assert [park.pin(line, i, t) for i, t in hits] == [(4, 0), (4, 0)]
    key = "chute.crossings/A@B#0:4:0"
    assert both["pass", key] == 1 and both["finding", key, levels[0], "mm", None] == 1
    for name in ("A", "B"):
        park.expect(both, "hunt.hits/" + name, True, 2)
    rows = park_map(5)
    rows["units"]["net"] = {"tested_with": "kg"}
    rows["net"] = [
        dict(id=f"N{i}", geometry=[[100, 0], [100, 50]], age_group=age, tested_with=weight, posts=["P"], corner=None)
        for i, (weight, age) in enumerate([(200, None), (199, None), (49, "toddlers"), (50, "toddlers")])
    ]
    sheet = rows["slide"][0]
    for n in [None, 0, 3]:
        if n is None:
            del sheet["posts"]
        else:
            sheet["posts"] = ["P"] * n
        answers = h.compare(rows)
        for net in rows["net"]:
            level = 50 if net["age_group"] == "toddlers" else 200
            weight = net["tested_with"]
            park.expect(answers, "net.tested/" + net["id"], weight < level, weight)
        park.expect(answers, "frame.posts/A", None if n is None else n > 2, n)
        park.expect(answers, "frame.sheet/A", None if n is None else n < 1, n)
        park.expect(answers, "post.load/P", None if n is None else True, 5 + int(bool(n)))
        park.expect(answers, "post.entries/P", None if n is None else True, 5 + (n or 0))
        if not n:
            park.expect(answers, "post.room/P@A", None)
        else:
            assert answers["pass", "post.near/A/P"] == n
    rows = park_map(5)
    rows["corner"] = [dict(id=f"X{i}", part_of=f"X{(i + 1) % 4}") for i in range(4)]
    rows["slide"][0]["corner"] = "X0"
    full = h.compare(rows)
    park.expect(full, "post.depth/P", True, 4)
    assert any(k[1] == "post.depth/P" and k[-1] is not None for k in full)
    del rows["net"]
    absent = h.compare(rows)
    assert absent["gap", "post.load/P", "missing_table", "net"] == 1
    assert absent["gap", "post.entries/P", "missing_table", "net"] == 1
    rows["net"] = []
    # Keep every drawing intersecting the survey. The omitted post Q
    # stands to its west. No new conclusive verdict can appear.
    rows["covers"] = dict(shell=[[-1000, -1000], [40000, -1000], [40000, 50000], [-1000, 50000]])
    rows["post"].pop()
    partial = h.compare(rows)
    assert any(k[0] == "gap" and k[2] == "outside_coverage" for k in partial)
    assert all(k[0] == "gap" or full[k] >= v for k, v in partial.items())


def transformations(h: Hosts) -> None:
    def invariant(rows: Rows) -> Answers:
        decisions = h.compare(rows)
        # The frame is straight and crosses at right angles. Splitting
        # preserves distances here. The slide.gap rule samples vertices.
        return Counter(k for k in decisions.elements() if not k[1].startswith("slide.gap/"))

    base = park_map(5)
    base["slide"] = base["slide"][:1]
    base["slide"][0]["geometry"] = [(-10000, 0), (10000, 0)]
    base["chute"][0]["geometry"] = [[0, -9000, 1900], [0, 18000, 300]]
    expected = invariant(base)
    for path in [[(10000, 0), (-10000, 0)], [(-10000, 0), (0, 0), (0, 0), (10000, 0)]]:
        copy = deepcopy(base)
        copy["slide"][0]["geometry"] = path
        assert expected == invariant(copy)

    mirror = deepcopy(base)
    for table in ("post", "slide", "chute", "pit"):
        for item in mirror[table]:
            drawing = item["geometry"]
            if table == "post":
                item["geometry"] = (-drawing[0], drawing[1])
            else:
                points = drawing["shell"] if table == "pit" else drawing
                points[:] = [[-x, *rest] for x, *rest in points]
    assert invariant(mirror) == expected


def unresolved(h: Hosts) -> None:
    # Only the valid permit gets a rule finding.
    walks: list[dict[str, Any]] = [dict(id="W", pace=101), dict(id="W", pace=101, kerb=[])]
    for walk in walks:
        walk["geometry"] = [[0, 0], [1000, 0]]
        answers = h.compare(dict(crs=CRS, permit=[dict(id="U", signed=False)], walk=[walk]))
        park.expect(answers, "permit.signed/U", True, 1)
        park.expect(answers, "schema.required_link/W@kerb", True)
        for rule in ("walk.first", "walk.middle", "walk.outline", "walk.pace", "walk.sideways"):
            assert answers["gap", f"{rule}/W", "schema", "W"] == 1

    # One absent target must not erase either occurrence of P. With a
    # partial survey the same id can instead be outside the window.
    for source in ("global", "partial", "absent", "rejected", "wrong kind"):
        rows = park_map(5)
        rows["slide"][0]["posts"] = ["P", "M", "P"]
        if source == "absent":
            del rows["post"]
        if source == "partial":
            rows["covers"] = dict(shell=[[-90000, -90000], [90000, -90000], [90000, 90000], [-90000, 90000]])
        if source == "rejected":
            rows["post"].append(dict(id="M", geometry=[0, 0], age_group="unknown"))
        if source == "wrong kind":
            rows["corner"] = [dict(id="M")]
        answers = h.compare(rows)
        wrong = source == "wrong kind"
        park.expect(answers, "frame.posts/A", None if wrong else True, 3)
        reason = {"absent": "missing_table", "partial": "outside_coverage"}.get(source, "schema")
        about = "M" if reason == "schema" else "post"
        assert answers["gap", "post.near/A/M", reason, about] == 1
        if source == "absent" or wrong:
            assert answers["gap", "post.near/A/P", reason, about] == 2
        else:
            assert answers["pass", "post.near/A/P"] == 2
        if source == "rejected":
            # The omitted neighbour is tied with the subject at zero.
            park.expect(answers, "post.clear/P", None)
        if source == "global":
            park.expect(answers, "schema.missing_target/A@posts", True)
            park.expect(answers, "post.load/P", True, 2)
            park.expect(answers, "post.entries/P", True, 3)


def bounds(h: Hosts) -> None:
    # Count only the complete metre-mark disks before the first hole.
    # Five clear marks leave the verdict open. Six prove a breach.
    path = [(0, 0), (100000, 0)]
    length = e.stations(path)[-1]
    marks = [park.pin(path, 0, D(x) / length) for x in range(0, int(length) + 1, 1000000)]
    whole = [(-200000, -200000), (200000, -200000), (200000, 200000), (-200000, 200000)]
    for edge in [50000, 59000, 150000]:
        shell = [(-20000, -20000), (edge, -20000), (edge, 20000), (-20000, 20000)]
        rows = dict(
            crs=CRS,
            slide=[],
            pit=[],
            net=[],
            walk=[],
            post=[],
            chute=[dict(id="C", geometry=[[*v, 0] for v in path], is_wet=False)],
            covers=dict(shell=whole, kinds=dict(post=dict(shell=shell))),
        )
        answers = h.compare(rows)
        count = next((i for i, mark in enumerate(marks) if not windows.covered(shell, [mark], 1000000)), len(marks))
        key = "chute.bare/C"
        complete = count == len(marks)
        expected: tuple[Any, ...]
        if count > 5:
            expected = ("finding", key, count, "", None if complete else "lower")
        else:
            assert not complete
            expected = ("gap", key, "outside_coverage", "post")
        assert [k for k in answers.elements() if k[1] == key] == [expected]
