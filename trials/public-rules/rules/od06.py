from math import sqrt

from cases import BAD, GAP, Sketch
from kinds import Curve
from loxodrome.rules import AtMost, Example, Measured, rule
from loxodrome.rules.rule import Expected


@rule("trial.od06", version=1, limit=AtMost("max_violations"))
def od06(curve: Curve) -> Measured:
    """Integrate normalized speed until chord and control polygon agree within tolerance."""
    u, v = curve.u, curve.v
    # Translations do not affect speed but both constant terms are required.
    _origin = u.a, v.a
    ux, uy = u.b, v.b
    vx, vy = 2 * u.c, 2 * v.c
    wx, wy = 3 * u.d, 3 * v.d
    length = curve.length_m
    n = 1
    lo, hi, h = 0.0, 0.0, 1.0
    while True:
        lo, hi = 0.0, 0.0
        h = 1 / n
        for i in range(n):
            a, b = i * h, (i + 1) * h
            # Bernstein controls of the quadratic velocity over [a,b].
            x0, y0 = ux + a * (vx + a * wx), uy + a * (vy + a * wy)
            x1, y1 = x0 + h * (vx / 2 + a * wx), y0 + h * (vy / 2 + a * wy)
            x2, y2 = ux + b * (vx + b * wx), uy + b * (vy + b * wy)
            lo += _norm(x0 + x1 + x2, y0 + y1 + y2)
            hi += _norm(x0, y0) + _norm(x1, y1) + _norm(x2, y2)
        if (hi - lo) * h / 3 < 0.00001:
            break
        n *= 2
    estimate = (lo + hi) * h / 6
    if length > estimate + 0.001 or length < estimate - 0.001:
        return Measured(1)
    return Measured(0)


def _norm(x: float, y: float) -> float:
    return sqrt(x * x + y * y)


def _curve(
    name: str,
    length: float | None,
    *expect: Expected,
    u: tuple[float, ...] = (0, 3, 0, 0),
    v: tuple[float, ...] = (0, 4, 0, 0),
) -> Example:
    s = Sketch()
    return s.case(name, Curve, *expect, u=s.cubic(u), v=s.cubic(v), **({} if length is None else {"length_m": length}))


EXAMPLES = [
    _curve("G Linear speed", 5),
    _curve("B Two mm long", 5.002, BAD),
    _curve("M Length missing", None, GAP),
    _curve("Exactly one mm", 5.001),
    _curve("Reversal at half", 0.5, u=(1, -1, 1, 0), v=(0, 0, 0, 0)),
    _curve("Curved parabola", 1.478942858, u=(0, 1, 0, 0), v=(0, 0, 1, 0)),
    _curve("Short by two mm", 4.998, BAD),
    _curve("Incomplete coefficients", 5, GAP, v=(0, 4, 0)),
]
