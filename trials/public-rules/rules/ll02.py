from cases import BAD, GAP, O, X, triple
from kinds import Boundary
from loxodrome.rules import AtMost, Measured, rule
from plan import cross, distance


@rule("trial.ll02", version=1, limit=AtMost("max_violations"))
def ll02(triple_row: Boundary) -> Measured:
    """The unsigned curvature of a lane boundary stays within 0.5 per metre."""
    a, b, c = triple_row.a, triple_row.b, triple_row.c
    product = distance(a, b) * distance(b, c) * distance(a, c)
    if product < 1e-20 or 2 * abs(cross(a, b, c)) > 0.5 * product:
        return Measured(1)
    return Measured(0)


EXAMPLES = [
    triple("G Collinear", Boundary, O, (1, 0), X),
    triple("B Unit circle", Boundary, O, (1, 1), (2, 0), BAD),
    triple("M Missing middle", Boundary, O, None, X, GAP),
    triple("Repeated ends count as infinite", Boundary, O, X, O, BAD),
    triple("Small nonzero product", Boundary, O, (1e-8, 0), (2e-8, 0), BAD),
    triple("Opposite orientation", Boundary, O, (1, -1), (2, 0), BAD),
    triple("Radius two", Boundary, O, (2, 2), X),
    triple("Below radius two", Boundary, O, (1.99, 1.99), (3.98, 0), BAD),
]
