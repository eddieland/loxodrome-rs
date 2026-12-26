from cases import BAD, GAP, XY, O, Sketch, X
from kinds import Support
from loxodrome.rules import AtMost, Example, Measured, rule
from loxodrome.rules.rule import Expected
from plan import cross, distance, in_box


@rule("trial.qg16", version=1, limit=AtMost("max_violations"))
def qg16(query: Support) -> Measured:
    """A nearby feature has a nonzero segment supporting the point."""
    p = query.spot
    x, y = p.x_m, p.y_m
    for line in query.lines:
        if in_box(line, x, y, 0.1):
            points = line.vertices
            for a, b in zip(points, points[1:]):
                if abs(cross(a, b, p)) < 0.1 * distance(a, b):
                    return Measured(0)
    return Measured(1)


def _point(name: str, p: XY, *expect: Expected, line: list[XY] | None = None) -> Example:
    s = Sketch()
    return s.case(name, Support, *expect, spot=s.vertex(p), lines=[s.chain(line if line is not None else [O, X])])


EXAMPLES = [
    _point("G Near line", (2, 0.05)),
    _point("B Strict distance", (2, 0.1), BAD),
    _point("M Unknown x", (None, 0), GAP),
    _point("Infinite extension inside feature box", (3, 0), line=[O, (1, 0), (4, 4)]),
    _point("Closed search square", (-0.1, 0)),
    _point("Beyond box", (-0.101, 0), BAD),
    _point("Zero length cannot support", O, BAD, line=[O, O]),
]
