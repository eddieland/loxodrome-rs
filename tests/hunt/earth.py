"""Independent WGS84 construction in micrometres. No engine or binary trig."""

from decimal import ROUND_HALF_UP, getcontext
from decimal import Decimal as D
from functools import lru_cache
from itertools import pairwise

getcontext().prec = 52
PI = D("3.14159265358979323846264338327950288419716939937510582")
DEG = PI / 180
STEP = DEG / 10**9
A = D(6378137) * 10**6
B = A * (1 - 1 / D("298.257223563"))
AXES = A, A, B
MAX = 20_000_000_000
Row = tuple[int, int]
Vector = tuple[D, ...]


def whole(x: D) -> int:
    return int(x.to_integral_value(rounding=ROUND_HALF_UP))


@lru_cache(8192)
def trig(x: D) -> tuple[D, D]:
    """Taylor series after reduction to the nearest quadrant."""
    quadrant = whole(2 * x / PI)
    x -= quadrant * PI / 2
    s, c = x, D(1)
    term = D(1)
    for i in range(2, 60, 2):
        term *= -x * x / ((i - 1) * i)
        c += term
        s += x * term / (i + 1)
    return ((s, c), (c, -s), (-s, -c), (-c, s))[quadrant % 4]


def angle(y: D, x: D) -> D:
    if x < 0:
        return (PI if y >= 0 else -PI) - angle(y, -x)
    if y < 0:
        return -angle(-y, x)
    if y > x:
        return PI / 2 - angle(x, y)
    if not x:
        return D(0)
    # Four bisections of the angle, then the series for arctangent.
    for _ in range(4):
        x += (x * x + y * y).sqrt()
    t = y / x
    return 16 * sum((t**i / (i if i % 4 == 1 else -i) for i in range(1, 47, 2)), D(0))


def dot(p: Vector, q: Vector) -> D:
    return sum((a * b for a, b in zip(p, q)), D(0))


def norm(p: Vector) -> D:
    return dot(p, p).sqrt()


def sub(p: Vector, q: Vector) -> Vector:
    return tuple(a - b for a, b in zip(p, q))


def blend(p: Vector, q: Vector, t: D) -> Vector:
    return tuple((1 - t) * a + t * b for a, b in zip(p, q))


@lru_cache(16384)
def basis(at: Row) -> tuple[Vector, Vector, Vector]:
    lon, lat = at
    s, c = trig(lon * STEP)
    u, v = trig(lat * STEP)
    return (-s, c, D(0)), (-u * c, -u * s, v), (v * c, v * s, u)


@lru_cache(32768)
def space(at: Row) -> Vector:
    # Stretch the unit ball to the ellipsoid. Its support point in
    # direction n comes from the unit vector parallel to the stretched n.
    r = tuple(a * x for a, x in zip(AXES, basis(at)[2]))
    length = norm(r)
    return tuple(a * x / length for a, x in zip(AXES, r))


def grid(p: Vector) -> Row:
    # Closest point by Lagrange multiplier. The normal is parallel to
    # p_i/(axis_i²+lambda), and the foot is on the ellipsoid.
    k = D(0)
    for _ in range(8):
        terms = [(x * a / (a * a + k)) ** 2 for a, x in zip(AXES, p)]
        delta = (sum(terms, D(0)) - 1) / (2 * sum((t / (a * a + k) for a, t in zip(AXES, terms)), D(0)))
        k += delta
        if abs(delta) < D("1e-20"):
            break
    x, y, z = (x / (a * a + k) for a, x in zip(AXES, p))
    lat = whole(angle(z, (x * x + y * y).sqrt()) / STEP)
    lon = (whole(angle(y, x) / STEP) + 180_000_000_000) % 360_000_000_000 - 180_000_000_000
    return (0 if abs(lat) == 90_000_000_000 else lon, lat)


def draw(origin: Row, turn: int, x: int, y: int) -> Row:
    """Shoot a normal through a point on the displaced tangent plane."""
    e, n, up = basis(origin)
    s, c = trig(turn * DEG)
    target = tuple(p + (x * c - y * s) * a + (x * s + y * c) * b for p, a, b in zip(space(origin), e, n))
    q = tuple(v / a for v, a in zip(target, AXES))
    d = tuple(v / a for v, a in zip(up, AXES))
    h = (dot(q, d) - (dot(q, d) ** 2 - dot(d, d) * (dot(q, q) - 1)).sqrt()) / dot(d, d)
    return grid(tuple(v - h * u for v, u in zip(target, up)))


def coordinates(origin: Row, at: Row, central: bool = False) -> tuple[D, D]:
    east, north, up = basis(origin)
    point = space(at)
    if central:
        scale = A / dot(point, up)
        point = tuple(v * scale for v in point)
    else:
        point = sub(point, space(origin))
    return dot(point, east), dot(point, north)


def project(origin: Row, at: Row, central: bool = False) -> Row:
    x, y = coordinates(origin, at, central)
    return whole(x), whole(y)


def ambiguous(origin: Row, at: Row) -> bool:
    return any(abs(v - whole(v)) > D("0.49") for v in coordinates(origin, at))


def chord(p: Row, q: Row) -> D:
    return norm(sub(space(p), space(q)))


def stations(line: list[Row]) -> list[D]:
    out = [D(0)]
    for p, q in pairwise(line):
        out.append(out[-1] + chord(p, q))
    return out


def along(line: list[Row], after: D) -> tuple[int, D] | None:
    marks = stations(line)
    for tolerance in (0, 1):
        for i, x in enumerate(marks):
            if abs(x - after) <= tolerance:
                return i, D(0)
    for i, (a, b) in enumerate(pairwise(marks)):
        if a < after < b:
            return i, (after - a) / (b - a)
    return None


def height(z: list[int | None], i: int, t: D) -> D | None:
    a = z[i]
    if t == 0:
        return None if a is None else D(a)
    b = z[i + 1]
    if b is None or a is None:
        return None
    return (1 - t) * a + t * b


def bearing(a: Row, b: Row, origin: Row | None = None) -> D | None:
    x, y = (v - w for v, w in zip(project(origin or a, b), project(origin or a, a)))
    if (x, y) == (0, 0):
        return None
    return (angle(D(x), D(y)) / DEG + 360) % 360


def heading(line: list[Row], index: int, at: Row) -> D | None:
    for i in [*range(index, len(line) - 1), *reversed(range(index))]:
        value = bearing(line[i], line[i + 1], at)
        if value is not None:
            return value
    return None


def turn(before: D, after: D) -> D:
    return 180 - ((180 + before - after) % 360 + 360) % 360
