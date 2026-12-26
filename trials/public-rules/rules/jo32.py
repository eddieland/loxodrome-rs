from cases import BAD, GAP, XY, O, Sketch, X, Y
from kinds import Junction, Segment
from loxodrome.rules import AtMost, Example, Measured, draw, rule
from loxodrome.rules.rule import Expected
from plan import intersects


@rule("trial.jo32", version=1, limit=AtMost("max_violations"))
def jo32(pair: Junction) -> Measured:
    """Roads meeting at the same grade need a shared endpoint ID."""
    p, q = pair.first, pair.second
    a, b, c, d = p.a, p.b, q.a, q.b
    # Read both ordinates even when X alone could reject the pair.
    for point in (a, b, c, d):
        _xy = point.x_m, point.y_m
    if not intersects(a, b, c, d):
        return Measured(0)
    first, second = p.layer, q.layer
    if (0 if first is None else first) != (0 if second is None else second):
        return Measured.nothing()
    l1, l2 = p.level, q.level
    if l1 is None:
        if l2 is not None:
            return Measured.nothing()
    elif l2 is None or l1 != l2:
        return Measured.nothing()
    if a.node in (c.node, d.node) or b.node in (c.node, d.node):
        return Measured(0)
    return Measured(1)


def _roads(
    name: str,
    *expect: Expected,
    start: XY = (2, -1),
    end: XY = (2, 1),
    layer: int | None = 0,
    level: str | None = None,
    shared: bool = False,
) -> Example:
    s = Sketch()
    s.rows.append(draw(Segment, "s", a=s.vertex(O, 1), b=s.vertex(X, 2), layer=0, level=None))
    s.rows.append(
        draw(Segment, "t", a=s.vertex(start, 1 if shared else 3), b=s.vertex(end, 4), layer=layer, level=level)
    )
    return s.case(name, Junction, *expect, first="s", second="t")


EXAMPLES = [
    _roads("G Bridge", layer=1),
    _roads("B Equal grade", BAD),
    _roads("M Missing endpoint", GAP, end=(2, None)),
    _roads("Shared ID", start=O, end=Y, shared=True),
    _roads("Shared place only", BAD, start=O, end=Y, layer=None),
    _roads("One level absent", level="0"),
    _roads("Collinear overlap", BAD, start=(1, 0), end=(3, 0)),
    _roads("Disjoint in X but incomplete", GAP, start=(6, 1), end=(7, None)),
]
