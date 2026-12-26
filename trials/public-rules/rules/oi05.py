from cases import BAD, GAP, XY, O, Sketch, X, Y
from kinds import Way
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, fails, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import cross, distance, intersects, same


@rule("trial.oi05", version=1, limit=AtMost("max_violations"))
def oi05(way: Way) -> Measured:
    """Report a retrace (2) before any nonparallel self-intersection (1)."""
    points = way.path.vertices
    if len(points) < 2:
        raise NoVerdict("too_short", way)
    for i in range(1, len(points)):
        if distance(points[i - 1], points[i]) == 0:
            raise NoVerdict("too_short", way)
    crossing = False
    for j in range(1, len(points)):
        a, b = points[j - 1], points[j]
        for k in range(1, j):
            c, d = points[k - 1], points[k]
            if (same(a, c) and same(b, d)) or (same(a, d) and same(b, c)):
                return Measured(2)
            if same(a, c) or same(b, d) or same(a, d) or same(b, c):
                continue
            if cross(a, b, c) != cross(a, b, d) and intersects(a, b, c, d):
                crossing = True
    if crossing:
        return Measured(1)
    return Measured(0)


def _way(name: str, points: list[XY], *expect: Expected) -> Example:
    s = Sketch()
    return s.case(name, Way, *expect, path=s.chain(points))


EXAMPLES = [
    _way("G Closed triangle", [O, X, Y, O]),
    _way("B Backtrack", [O, X, O], fails("Q", 2, at=O)),
    _way("M Missing northing", [O, (4, None), O], GAP),
    _way("End on interior", [O, X, Y, (2, 0)], BAD),
    _way("Parallel partial retrace", [O, X, (1, 0)]),
    _way("Collapsed segment", [O, O], no_verdict("Q", "too_short")),
    _way("Cross then retrace", [O, (4, 4), Y, X, Y], fails("Q", 2, at=O)),
    _way("Bow tie", [O, (4, 4), Y, X], BAD),
]
