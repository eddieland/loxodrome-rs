from math import ceil, sqrt

from cases import GAP, O, X, Y, triple
from kinds import Bend
from loxodrome.rules import AtMost, Measured, NoVerdict, fails, no_verdict, rule
from plan import distance


@rule("trial.at11", version=1, limit=AtMost("max_deviation_um"))
def at11(bend: Bend) -> Measured:
    """Main car roads stay near their sampled quadratic bend."""
    a, b, c = bend.a, bend.b, bend.c
    left, right = distance(a, b), distance(b, c)
    if left == 0 or right == 0:
        raise NoVerdict("too_short", bend)
    ax, ay = a.x_m - b.x_m, a.y_m - b.y_m
    cx, cy = c.x_m - b.x_m, c.y_m - b.y_m
    cosine = (ax * cx + ay * cy) / (left * right)
    # cos(140 degrees) through cos(80 degrees).
    if cosine < -0.766044443118978 or cosine > 0.17364817766693041:
        return Measured.nothing()
    best = min(left, right)
    for i in range(1, 4):
        t = i / 4
        u = 1 - t
        x = u * u * ax + t * t * cx
        y = u * u * ay + t * t * cy
        best = min(best, sqrt(x * x + y * y))
    if best <= 0.15 * (left + right):
        return Measured.nothing()
    return Measured(ceil(best * 1_000_000))


EXAMPLES = [
    triple("G Inside one metre", Bend, (-2, 0), O, (0, 2)),
    triple("B Both limits exceeded", Bend, (-4, 0), O, Y, fails("Q", 1_414_214, at=O)),
    triple("M Last vertex missing", Bend, (-4, 0), O, None, GAP),
    triple("Zero leg", Bend, O, O, X, no_verdict("Q", "too_short")),
    triple("Straight", Bend, (-4, 0), O, X),
    triple("Long asymmetric legs fail the ratio gate", Bend, (-2, 0), O, (0, 20)),
    triple("Acute", Bend, X, O, (4, 4)),
    triple("Exactly one metre", Bend, (-2.4, 0), O, (0, 3.2)),
    triple("First unit above the limit", Bend, (-2.4000012, 0), O, (0, 3.2000016), fails("Q", 1_000_001, at=O)),
]
