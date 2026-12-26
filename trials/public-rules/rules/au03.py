from math import ceil, sqrt

from cases import XYZ, O, Sketch
from kinds import Centre
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, fails, no_verdict, rule
from loxodrome.rules.rule import Expected


@rule("trial.au03", version=1, limit=AtMost("max_displacement_um"))
def au03(row: Centre) -> Measured:
    """Custom samples stay near the plane fitted to all boundary points."""
    if row.planar:
        raise NoVerdict("missing_value", "3D mode")
    point = row.spot
    vertices = row.boundary
    n = len(vertices)
    if n < 3:
        raise NoVerdict("too_short", row)
    sx, sy, sz = 0.0, 0.0, 0.0
    for p in vertices:
        sx += p.x_m
        sy += p.y_m
        sz += p.z_m
    x, y, z = sx / n, sy / n, sz / n
    matrix = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    for v in vertices:
        r = [v.x_m - x, v.y_m - y, v.z_m - z]
        for i in range(3):
            for j in range(3):
                matrix[i * 3 + j] += r[i] * r[j]
    # Rotate the displacement too. Its coordinates become projections
    # on the three orthonormal eigenvectors of the scatter matrix.
    offset = [point.x_m - x, point.y_m - y, point.z_m - z]
    for _sweep in range(12):
        for a, b in ((0, 1), (0, 2), (1, 2)):
            off = matrix[3 * a + b]
            if off == 0:
                continue
            ratio = (matrix[4 * b] - matrix[4 * a]) / (2 * off)
            tangent = 1 / (abs(ratio) + sqrt(1 + ratio * ratio))
            if ratio < 0:
                tangent = -tangent
            cos = 1 / sqrt(1 + tangent * tangent)
            sin = tangent * cos
            for k in range(3):
                u, w = matrix[k * 3 + a], matrix[k * 3 + b]
                matrix[k * 3 + a] = cos * u - sin * w
                matrix[k * 3 + b] = sin * u + cos * w
            for m in range(3):
                h, g = matrix[a * 3 + m], matrix[b * 3 + m]
                matrix[a * 3 + m] = cos * h - sin * g
                matrix[b * 3 + m] = sin * h + cos * g
            matrix[3 * a + b] = 0.0
            matrix[3 * b + a] = 0.0
            da, db = offset[a], offset[b]
            offset[a] = cos * da - sin * db
            offset[b] = sin * da + cos * db
    least = 0
    for axis in range(1, 3):
        if matrix[4 * axis] < matrix[4 * least]:
            least = axis
    return Measured(ceil(abs(offset[least]) * 1_000_000))


def _sample(name: str, point: XYZ | None, *expect: Expected, planar: bool = False, flat: bool = False) -> Example:
    s = Sketch()
    boundary = [s.vertex((x, y, 0 if flat else x)) for x, y in ((0, 0), (0, 4), (4, 4), (4, 0))]
    values = {"spot": s.vertex(point)} if point is not None else {}
    return s.case(name, Centre, *expect, planar=planar, boundary=boundary, **values)


EXAMPLES = [
    _sample("G Normal distance smaller than vertical error", (2, 1, 2.12)),
    _sample("B Below plane", (2, 1, 1.8), fails("Q", 141422, at=O)),
    _sample("M No custom line", None, no_verdict("Q", "missing_link")),
    _sample("Planar mode", (1, 1, 5), no_verdict("Q", "missing_value"), planar=True),
    _sample("Opposite side", (2, 1, 2.2), fails("Q", 141422, at=O)),
    _sample("Exactly at threshold", (1, 1, 0.1), flat=True),
    _sample("Horizontal with negative Z", (0, 3, -0.11), fails("Q", 110000, at=O), flat=True),
    _sample("One unit over", (1, 1, 0.100001), fails("Q", 100001, at=O), flat=True),
]
