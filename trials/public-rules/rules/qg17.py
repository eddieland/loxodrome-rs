from cases import BAD, GAP, XY, O, R, Sketch, X, Y
from kinds import Interior
from loxodrome.rules import AtMost, Example, Measured, rule
from loxodrome.rules.rule import Expected
from plan import in_box, position


@rule("trial.qg17", version=1, limit=AtMost("max_violations"))
def qg17(query: Interior) -> Measured:
    """Every polygon hit must strictly contain the point, with at least one hit."""
    x, y = query.spot.x_m, query.spot.y_m
    found = False
    for area in query.areas:
        if in_box(area.shell, x, y, 0.01):
            found = True
            if not area.valid or position(area, x, y) != 1:
                return Measured(1)
    if found:
        return Measured(0)
    return Measured(1)


def _query(
    name: str, xy: XY, *expect: Expected, triangle: bool = False, invalid: bool = False, empty: bool = False
) -> Example:
    s = Sketch()
    areas = [] if empty else [s.polygon(R)]
    if triangle:
        areas.append(s.polygon([O, X, Y]))
    if invalid:
        areas.append(s.polygon([O, (4, 4), X, Y], valid=False))
    return s.case(name, Interior, *expect, spot=s.vertex(xy), areas=areas)


EXAMPLES = [
    _query("G In square", (3, 3)),
    _query("B One hit fails", (3, 3), BAD, triangle=True),
    _query("M Missing ordinate", (3, None), GAP),
    _query("No candidates", (1, 1), BAD, empty=True),
    _query("Boundary", (4, 1), BAD),
    _query("Invalid bow tie among hits", (1, 3), BAD, invalid=True),
    _query("Every hit passes", (1, 1), triangle=True),
]
