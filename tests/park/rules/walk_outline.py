from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Measured,
    NoVerdict,
    Place,
    draw,
    fails,
    line_through,
    mm,
    no_verdict,
    rule,
)

from tests.park.kinds import Kerb, Walk, own_crossings


@rule("walk.outline", version=1, limit=AtMost("max_crossings"))
def walk_outline(walk: Walk) -> Measured:
    """The kerbs and their joins must enclose one simple area."""
    left, right = walk.left, walk.right
    ring = line_through(_side(left) + _side(right)[::-1] + [left.start()])
    hits = own_crossings(ring)
    if not hits:
        return Measured(0).at(ring.start())
    return Measured(len(hits)).at(hits[0])


def _side(kerb: Kerb) -> list[Place]:
    # One collapsed kerb can leave a simple triangle with no crossings.
    points = kerb.places()
    if all(points[0].distance_to(p) == mm(0) for p in points):
        raise NoVerdict("too_short", kerb)
    return points


def _walk(*left: tuple[float, float]) -> list[Drawn]:
    return [
        draw(Walk, "W", [(0, 1.5), (10, 1.5)], left="WL", right="WR", kerb=["WL", "WR"]),
        draw(Kerb, "WL", list(left)),
        draw(Kerb, "WR", [(0, 0), (10, 0)]),
    ]


EXAMPLES = [
    Example("Parallel kerbs", _walk((0, 3), (10, 3))),
    Example("Crossed joins", _walk((10, 3), (0, 3)), fails("W", 1, at=(5, 1.5))),
    Example("A bend crosses the right kerb twice", _walk((0, 3), (5, -3), (10, 3)), fails("W", 2, at=(2.5, 0))),
    Example("Shared start", _walk((0, 0), (10, 3))),
    Example("Missing kerb", _walk((0, 3), (10, 3))[:2], no_verdict("W", "schema")),
]
