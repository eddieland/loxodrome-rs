from math import floor

from cases import XY, O, Sketch, X
from kinds import Step
from loxodrome.rules import AtLeast, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import distance


@rule("trial.qg18", version=1, limit=AtLeast("min_edge_um"))
def qg18(edge: Step) -> Measured:
    """A non-noise edge is long enough."""
    length = distance(edge.a, edge.b)
    if length <= 0.1:
        return Measured.nothing()
    # For an integer lower bound n, floor(x) < n exactly when x < n.
    return Measured(floor(length * 1_000_000))


def _walk(name: str, points: list[XY], *expect: Expected, ring: bool = False) -> Example:
    s = Sketch()
    vertices = [s.vertex(p) for p in points]
    if ring and points[0] != points[-1]:
        vertices.append(vertices[0])
    for i, (a, b) in enumerate(zip(vertices, vertices[1:])):
        s.rows.append(draw(Step, str(i), [O], a=a, b=b))
    return Example(name, s.rows, *expect)


EXAMPLES = [
    _walk("G At the upper limit", [O, (2, 0)]),
    _walk("B One metre", [O, (1, 0)], fails("0", 1_000_000, at=O)),
    _walk("M Incomplete endpoint", [O, (1, None)], no_verdict("0", "missing_value")),
    _walk("At the noise floor", [O, (0.1, 0)]),
    _walk("Implicit last edge", [O, X, (0, 1)], fails("2", 1_000_000, at=O), ring=True),
    _walk("Explicit closure once", [O, X, (0, 1), O], fails("2", 1_000_000, at=O), ring=True),
    _walk(
        "No bridge over a gap",
        [O, (None, 1), (1, 0)],
        no_verdict("0", "missing_value"),
        no_verdict("1", "missing_value"),
    ),
    _walk("Just short", [O, (1.999999, 0)], fails("0", 1_999_999, at=O)),
]
