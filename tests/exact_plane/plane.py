"""Plan geometry in micrometres. Supply integer or Fraction coordinates."""

from collections.abc import Iterator
from fractions import Fraction as Q
from itertools import groupby, pairwise
from math import isqrt
from typing import NamedTuple

Scalar = int | Q
Point = tuple[Scalar, Scalar]
Line = list[Point]
Bounds = tuple[Scalar, Scalar]


def sub(a: Point, b: Point) -> Point:
    return a[0] - b[0], a[1] - b[1]


def dot(a: Point, b: Point) -> Scalar:
    return a[0] * b[0] + a[1] * b[1]


def cross(a: Point, b: Point) -> Scalar:
    return a[0] * b[1] - a[1] * b[0]


def distance2(a: Point, b: Point) -> Scalar:
    v = sub(a, b)
    return dot(v, v)


def root(q: Scalar, bits: int = 80) -> Bounds:
    """Closed dyadic enclosure of sqrt(q), exact for rational roots."""
    q = Q(q)
    a, b = isqrt(q.numerator), isqrt(q.denominator)
    if a * a == q.numerator and b * b == q.denominator:
        return Q(a, b), Q(a, b)
    scale = 1 << bits
    k = isqrt(q * scale**2 // 1)
    return Q(k, scale), Q(k + 1, scale)


def length(line: Line, bits: int = 80) -> Bounds:
    lo = hi = Q(0)
    for a, b in pairwise(line):
        lower, upper = root(distance2(a, b), bits)
        lo += lower
        hi += upper
    return lo, hi


def interpolate(a: Point, b: Point, t: Scalar) -> Point:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


class Foot(NamedTuple):
    distance2: Scalar
    edge: int
    fraction: Q
    point: Point

    @property
    def station(self) -> Q:
        return self.edge + self.fraction


def project(a: Point, b: Point, p: Point, i: int = 0) -> Foot:
    v = sub(b, a)
    t = Q(dot(sub(p, a), v), dot(v, v)) if a != b else Q(0)
    t = max(Q(0), min(Q(1), t))
    f = interpolate(a, b, t)
    return Foot(distance2(p, f), i, t, f)


def nearest(line: Line, p: Point, tie_um: int = 0) -> Foot:
    """First foot within tie_um of the true minimum, including equality."""
    if tie_um < 0:
        raise ValueError("negative tie allowance")
    feet = [project(a, b, p, i) for i, (a, b) in enumerate(pairwise(line))]
    best = min(f.distance2 for f in feet)
    for f in feet:
        # sqrt(d) <= sqrt(best) + tie. Square only nonnegative sides.
        excess = f.distance2 - best - tie_um**2
        if excess <= 0 or excess**2 <= 4 * best * tie_um**2:
            return f
    raise AssertionError("minimum must qualify")


def side(line: Line, p: Point) -> int:
    i = nearest(line, p).edge
    z = cross(sub(line[i + 1], line[i]), sub(p, line[i]))
    return (z > 0) - (z < 0)


def stretch(line: Line, start: Scalar, end: Scalar) -> Line:
    """Walk between exact stations (edge index plus fraction), in request order."""
    if not (0 <= start <= len(line) - 1 and 0 <= end <= len(line) - 1):
        raise ValueError("station off line")
    if start > end:
        return stretch(line, end, start)[::-1]

    def at(s: Scalar) -> Point:
        i = min(int(s), len(line) - 2)
        return interpolate(line[i], line[i + 1], Q(s) - i)

    return [at(start)] + [p for i, p in enumerate(line) if start < i < end] + [at(end)]


def between(line: Line, p: Point, q: Point) -> Line:
    return stretch(line, nearest(line, p).station, nearest(line, q).station)


def contacts(a: Point, b: Point, c: Point, d: Point) -> set[Q]:
    """Fractions on the first edge, with both ends of a common interval."""
    u, v, w = sub(b, a), sub(d, c), sub(c, a)
    det = cross(u, v)
    if det:
        t, s = Q(cross(w, v), det), Q(cross(w, u), det)
        return {t} if 0 <= t <= 1 and 0 <= s <= 1 else set()
    ts = {f.fraction for p in (c, d) if (f := project(a, b, p)).distance2 == 0}
    ts.update(Q(i) for i, p in enumerate((a, b)) if project(c, d, p).distance2 == 0)
    return ts if a != b else ({Q(0)} if ts else set())


def clean(line: Line) -> Line:
    return [p for p, _ in groupby(map(tuple, line))]


def crossings(first: Line, second: Line) -> list[tuple[Q, Point]]:
    """Ordered (station, point) pairs on the first walk, after removing repeats."""
    first, second = clean(first), clean(second)
    hits = {}
    for i, (a, b) in enumerate(pairwise(first)):
        for c, d in pairwise(second):
            for t in contacts(a, b, c, d):
                hits[i + t] = interpolate(a, b, t)
    return sorted(hits.items())


def retraces(a: Point, b: Point, c: Point, room_um: int = 0) -> bool:
    u, v = sub(a, b), sub(c, b)
    limit = room_um**2 * max(dot(u, u), dot(v, v))
    return dot(u, v) > 0 and (cross(u, v) == 0 or dot(u, v) ** 2 > limit >= cross(u, v) ** 2)


def own(line: Line, room_um: int = 0) -> Line:
    line = clean(line)
    hits = {}
    edges = list(pairwise(line))
    for i, (a, b) in enumerate(edges):
        for j, (c, d) in enumerate(edges[:i]):
            if j == i - 1:
                if retraces(c, a, b, room_um):
                    hits[i] = a
            elif j == 0 and i == len(edges) - 1 and b == c:
                if retraces(a, b, d, room_um):
                    hits[0] = b
            else:
                for t in contacts(c, d, a, b):
                    hits[j + t] = interpolate(c, d, t)
    return list(dict.fromkeys(hits[k] for k in sorted(hits)))


def inside(rings: list[Line], p: Point) -> bool:
    parity = False
    for ring in rings:
        for a, b in pairwise([*ring, ring[0]]):
            if project(a, b, p).distance2 == 0:
                return True
            if (a[1] > p[1]) != (b[1] > p[1]):
                if (cross(sub(b, a), sub(p, a)) > 0) == (b[1] > a[1]):
                    parity = not parity
    return parity


def turns(line: Line) -> Iterator[tuple[Point, Point]]:
    """Exact signed angle as (clockwise sine, cosine) times a common positive factor."""
    line = clean(line)
    if len(line) < 2 or any(distance2(a, b) > 20_000_000_000**2 for a, b in pairwise(line)):
        raise ValueError("too_short")
    for a, b, c in zip(line, line[1:], line[2:], strict=False):
        u, v = sub(b, a), sub(c, b)
        yield b, (-cross(u, v), dot(u, v))
