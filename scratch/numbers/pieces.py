"""Reach is one metre from the judged zone. A linked zone cannot increase it."""

from math import hypot
from probes import fixture, SCHEMA, LIMIT, compile_py, native, judge, short
from loxodrome.rules.run import Map
from loxodrome.rules import core as c

code = '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule
from FOLDER.kinds import Zone, Yard, Post

@rule("zone.posts", version=1, limit=AtMost("max_count"), reach=meters(1))
def count(zone: Zone) -> Measured:
    """Count posts at the linked region."""
    return Measured(len(near(Post, zone.other, meters(1))))

EXAMPLES = [Example("Same footprint", [
    draw(Zone,"A",[(0,0),(3,0),(0,3)],other="B"),
    draw(Yard,"B",[(0,0),(3,0),(0,3)]),
    draw(Post,"P",[(1,1)])], fails("A",1,at=(0,0)))]
'''
schema = (
    SCHEMA.replace('link = "Zone"', 'link = "Yard"')
    + """
[kind.Yard]
is = "area"
about = "Neighbouring region."
"""
)
use = fixture("pieces", schema, code, LIMIT)
dest = use.folder / "test.wasm"
compile_py(use, dest)
O = [0, 0]
square = [O, [0, 100000], [100000, 100000], [100000, 0]]
# The cutout touches the outer square at three vertices, including the start corner.
outline = square + [O, [100000, 50000], [50000, 100000]]
inset = square + [O, [95000, 50000], [50000, 95000]]
# In metres in the WGS84 tangent plane at O, rounded to the micrometre.
# Distance from (x/2,y/2) to each side of the triangle by |cross| / side.
x, y = 11.131949, 11.057428
p0 = (x / 2, y / 2)
tri = [(0, 0), (x / 2, y), (x, y / 2), (0, 0)]
sides = []
for (u, v), (a, b) in zip(tri, tri[1:]):
    dx, dy = a - u, b - v
    px, py = p0[0] - u, p0[1] - v
    assert 0 <= px * dx + py * dy <= dx * dx + dy * dy
    sides.append((px * dy - py * dx) / hypot(dx, dy))
assert min(sides) > 1.001  # inside the cutout and outside the required margin
print("independent distances to cutout sides m", sides)
for shape in [square, outline, inset]:
    for cut in [False, True]:
        zones = [dict(id="A", at=shape, other="B")]
        rows = {
            "zone": zones,
            "yard": [dict(id="B", at=square)],
            "post": [] if cut else [dict(id="P", at=[[50000, 50000]])],
        }
        on = Map.of_rows(use.schema, rows)
        assert not on.problems
        if not cut:
            ids = {c.id_of(i): i for k in [1, 2, 3] for i in c.things(k)}
            i, j = ids["A"], ids["B"]
            c.begin(i, -1)
            p = c.place_on(ids["P"], 0)
            print(
                "holds A,B",
                c.area_holds(i, p),
                c.area_holds(j, p),
                "A border distance m",
                c.place_distance(p, c.border_nearest(i, p)) / 1e6,
            )
        on.close()
        if shape == square and cut:
            continue  # the post is inside, so keep it
        plain = judge(use, rows)
        compiled = native(use, dest, rows)
        print(
            "shape",
            ["solid", "touching", "inset"][[square, outline, inset].index(shape)],
            "piece",
            cut,
            short(plain),
            short(compiled),
        )
        assert plain == compiled and not plain["stopped"]
