"""Geometry checks on stored nanodegrees, with independent WGS84 calculations."""

import mpmath as m
from probes import SCHEMA, Path
from loxodrome.rules.load import schema_at
from loxodrome.rules.run import Map
from loxodrome.rules import core as c

m.mp.dps = 60
a = m.mpf(6378137)
f = 1 / m.mpf("298.257223563")
e2 = f * (2 - f)


def xyz(pt):
    lat, lon = [m.radians(m.mpf(v) / 10**9) for v in pt]
    n = a / m.sqrt(1 - e2 * m.sin(lat) ** 2)
    return m.matrix([n * m.cos(lat) * m.cos(lon), n * m.cos(lat) * m.sin(lon), n * (1 - e2) * m.sin(lat)])


def chord(p, q):
    return m.norm(xyz(q) - xyz(p))


base = Path("target/geometry")
base.mkdir(exist_ok=True)
(base / "schema.toml").write_text(SCHEMA)
schema = schema_at(base)


def opened(rows):
    on = Map.of_rows(schema, rows)
    assert not on.problems, on.problems
    ids = {c.id_of(i): i for k in range(3) for i in c.things(k)}
    c.begin(next(iter(ids.values())), -1)
    return on, ids


O = [0, 0]
E = [0, 100000]
N = [100000, 0]
W = [0, -100000]
S = [-100000, 0]


def rail(name, pts):
    return dict(id=name, at=pts)


def coords(p):
    return [int(c.place_lat_ndeg(p)), int(c.place_lon_ndeg(p))]


for line in [
    [O, O],
    [O, [0, 1]],
    [O, E, E, N],
    [[0, 179999999999], [0, -179999999999]],
    [[89950000000, 0], [89950000000, -180000000000]],
    [O, [0, 179000000]],
]:
    on, ids = opened({"rail": [rail("A", line)]})
    i = ids["A"]
    want = sum(chord(x, y) for x, y in zip(line, line[1:]))
    got = c.line_length(i) / 1e6
    middle = c.place_along(i, c.line_length(i) / 2)
    print(
        "line m", line, got, m.nstr(want, 16), "mid", coords(middle), "end", coords(c.place_along(i, c.line_length(i)))
    )
    assert abs(got - want) < 1e-7 and coords(c.place_along(i, c.line_length(i))) == line[-1]
    assert c.place_along(i, -2) == -2
    on.close()
for pts in [[O, O], [O, N], [O, O, N]]:
    for rev in [False, True]:
        rows = [dict(id="A", at=pts, heights_mm=[100, 200] + [300] * (len(pts) - 2)), rail("B", [O, E])]
        on, ids = opened({"rail": rows[::-1] if rev else rows})
        i, j = ids["A"], ids["B"]
        near = c.line_nearest(i, c.place_on(j, 0))
        print(
            "contact",
            pts,
            "reversed",
            rev,
            "A/B, B/A",
            *[c.list_count(c.crossings(x, y)) for x, y in [(i, j), (j, i)]],
            "nearest height um",
            c.place_height(near),
        )
        assert c.place_height(near) == 100000
        on.close()


# In the equatorial plane the projected axes are ECEF Y and Z.
def uv(p):
    return [int(m.nint(x * 10**6)) for x in xyz(p)[1:]]


want = uv(E)[0] * uv(N)[1] / 10**12
for poly in [[O, E, N, O, W, S], [O, E, N, O, S, W]]:
    inside = [[25000, 25000], [-25000, -25000], O]
    on, ids = opened(
        {"zone": [dict(id="Z", at=poly)], "post": [dict(id=str(i), at=[pt]) for i, pt in enumerate(inside)]}
    )
    z = ids["Z"]
    c.begin(z, -1)
    held = [c.area_holds(z, c.place_on(ids[str(i)], 0)) for i in range(3)]
    print(
        "touching triangles",
        poly,
        "holds",
        held,
        "own contacts",
        c.list_count(c.own_crossings(z)),
        "m2",
        c.area_size(z),
        "reference m2",
        want,
    )
    assert held == [1, 1, 1] and c.list_count(c.own_crossings(z)) == 1
    on.close()
# A line 0.15 degrees each side of its first point, permitted under the row limit.
on, ids = opened({"rail": [rail("R", [O, [0, -150000000], [0, 150000000]])]})
i = ids["R"]
x, y = c.place_on(i, 1), c.place_on(i, 2)
print(
    "long edge distance m",
    c.place_distance(x, y) / 1e6,
    "reference chord m",
    float(chord([0, -150000000], [0, 150000000])),
)
on.close()
# The maximum extent is from O, irrespective of the number of trips.
for n in [558, 559]:
    pts = [O] + [[0, (-1) ** i * 179000000] for i in range(422)] + [[0, 46 * (i % 2)] for i in range(n + 1)]
    on, ids = opened({"rail": [rail("R", pts)]})
    i = ids["R"]
    length = c.line_length(i)
    end = c.place_along(i, length)
    ref = 2 * chord(O, [0, 179000000]) + 421 * chord([0, -179000000], [0, 179000000]) + n * chord(O, [0, 46])
    print(
        "retrace",
        n,
        len(pts),
        "length um",
        length,
        "reference um",
        m.nstr(ref * 1e6, 20),
        "before end um",
        c.length_before(i, c.place_on(i, -1)),
        "place_along",
        coords(end) if end >= 0 else end,
        "expected",
        pts[-1],
    )
    on.close()
# Direct three-point check. The two candidates which tie should sort by id.
from probes import fixture, LIMIT, compile_py, judge, native, short

rule = '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule
from FOLDER.kinds import Rail, Post

@rule("rail.posts", version=1, limit=AtMost("max_count"), reach=meters(2))
def posts(rail: Rail) -> Measured:
    """Report the nearest post first."""
    found = near(Post, rail.start(), meters(2))
    for post in found:
        post.name_in_finding()
    return Measured(len(found))

EXAMPLES = [Example("One", [draw(Rail,"R",[(0,0),(1,0)]), draw(Post,"A",[(1,0)])], fails("R",1,at=(0,0)))]
'''
use = fixture("ties", SCHEMA, rule, LIMIT)
dest = use.folder / "test.wasm"
compile_py(use, dest)
posts = [dict(id=s, at=[[0, x]]) for s, x in [("Z", 10000), ("A", -10000), ("M", 5000)]]
for order in [posts, posts[::-1]]:
    rows = dict(rail=[rail("R", [O, O])], post=order)
    p = judge(use, rows)
    print("near order", short(p))
    assert p == native(use, dest, rows) and p["findings"][0]["subjects"] == ["R", "M", "A", "Z"]
