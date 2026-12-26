from math import sqrt

from cases import BAD, GAP, Sketch
from kinds import Borders
from loxodrome.rules import AtMost, Example, Measured, rule
from loxodrome.rules.rule import Expected


@rule("trial.od08", version=1, limit=AtMost("max_violations"))
def od08(pair: Borders) -> Measured:
    """Compare same-side borders at both ends and all real stationary points."""
    left, right = pair.left, pair.right
    a, b = left.a - right.a, left.b - right.b
    c, d = left.c - right.c, left.d - right.d
    stations = [0.0, 1.0]
    # Do not clip roots to the shared interval.
    if d == 0:
        if c != 0:
            stations.append(-b / (2 * c))
    else:
        delta = c * c - 3 * d * b
        if delta == 0:
            stations.append(-c / (3 * d))
        elif delta > 0:
            # Avoid cancellation for the smaller root.
            q = -c - sqrt(delta) if c >= 0 else -c + sqrt(delta)
            stations.append(q / (3 * d))
            stations.append(b / q)
    for x in stations:
        if a + x * (b + x * (c + x * d)) < -1e-6:
            return Measured(1)
    return Measured(0)


def _offset(name: str, left: tuple[float, ...], *expect: Expected, right: tuple[float, ...] = (0, 0, 0, 0)) -> Example:
    s = Sketch()
    return s.case(name, Borders, *expect, left=s.cubic(left), right=s.cubic(right))


EXAMPLES = [
    _offset("G Increasing", (1, 1, 0, 0)),
    _offset("B Minimum at three", (8, -6, 1, 0), BAD),
    _offset("M No right profile", (2, 0, 0, 0), GAP, right=()),
    _offset("Exact negative tolerance", (-1e-6, 0, 0, 0)),
    _offset("Right wins only at end", (2, -1, 0, 0), BAD, right=(1.1, 0, 0, 0)),
    _offset("Cubic minimum at the end", (1, 0, -3, 2), right=(0, 0, 0, 0)),
    _offset("Two stationary points", (3, 0, -3, 1), BAD),
    _offset("Repeated derivative root to the left", (1, 12, 6, 1), BAD),
]
