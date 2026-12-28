"""Small synthetic surveys and changes that preserve the question."""

from collections import Counter
from copy import deepcopy
from typing import Any

from . import earth as e
from . import park
from . import plane as p
from .check import CRS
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


def run(long: bool) -> None:
    with hosts() as h:
        boundaries(h)
        transformations(h)
        for i in range(360 if long else 6):
            rows = park_map(i)
            answers = h.compare(rows)
            park.check(rows, answers)
            if i % 15 == 0:
                assert lower(answers) == lower(h.compare(altered(rows)))
        assert h.split_count
        print(f"{h.count} whole snapshots, {h.split_count} with multiple pieces")


def limits() -> Rows:
    # Half a millimetre on both edges of a band. Put the second pair a
    # metre north of the first so that each crosses just one partner.
    rows: Rows = dict(crs=CRS, slide=[], net=[], post=[], pit=[], chute=[])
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


def boundaries(h: Hosts) -> None:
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
    rows["chute"] = [
        dict(id="A", geometry=[[0, 0, 0], [10, 0, 0]], is_wet=False),
        dict(id="B", geometry=[[4, -1, 0], [5, 3, 0], [4, -2, 0]], is_wet=False),
    ]
    both = h.compare(rows)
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
