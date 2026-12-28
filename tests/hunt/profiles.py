"""High precision walk. Fit squared gaps from three distances, enumerate
all pairs of candidate sites and integrate the winning polynomial.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal as D
from itertools import combinations, pairwise, product
from typing import Any

from .earth import MAX, Row, Vector, blend, chord, dot, project, stations, sub

ZERO, ONE = D(0), D(1)
EPS = D("1e-36")  # remove noise in the last decimal digits after fitting
Bank = list[tuple[Row, int | None]]


def chain(lines: list[Bank]) -> Bank:
    if not lines or any(len(line) < 2 for line in lines):
        raise ValueError("too_short")
    # Exhaustive choices in order, drawn first.
    for flips in product([1, -1], repeat=len(lines)):
        paths = [line[::step] for line, step in zip(lines, flips)]
        if all(a[-1][0] == b[0][0] for a, b in pairwise(paths)):
            return sum(paths, [])
    raise ValueError("too_short")


def orient(left: Bank, right: Bank) -> Bank:
    a, b = left[0][0], left[-1][0]

    def length(p: Row, q: Row) -> D:
        # Move one end to longitude zero. Reflections give identical
        # arguments even when a final decimal digit could break a tie.
        y, z = sorted([p[1], q[1]])
        delta = abs(p[0] - q[0])
        return chord((0, y), (min(delta, 360000000000 - delta), z))

    def key(bank: Bank) -> tuple[D, bool]:
        c, d = bank[0][0], bank[-1][0]
        return length(a, c) + length(b, d), (a[::-1] < b[::-1]) != (c[::-1] < d[::-1])

    if right and (key(right[::-1]) < key(right) or (right[0][0] == right[-1][0] and a[::-1] < b[::-1])):
        return right[::-1]
    return right


def squared(a: Vector, b: Vector) -> D:
    diff = sub(a, b)
    return dot(diff, diff)


def roots(a: D, b: D, c: D) -> list[D]:
    scale = max(abs(a), abs(b), abs(c), ONE)
    if abs(a) < EPS * scale:
        return [] if abs(b) < EPS * scale else [-c / b]
    h = -b / (2 * a)
    delta = h * h - c / a
    if delta <= 0:
        return []
    return [h - delta.sqrt(), h + delta.sqrt()]


@dataclass
class Poly:
    """Height or squared distance, in the local coordinate of one interval."""

    a: D
    b: D
    c: D
    signed: bool

    def value(self, x: D) -> D:
        y = (self.a * x + self.b) * x + self.c
        return y if self.signed else max(ZERO, y).sqrt()

    def slope(self, x: D, incoming: bool) -> D:
        if self.signed:
            return self.b
        v = self.value(x)
        if v <= D("1e-13"):
            return (-1 if incoming else 1) * max(ZERO, self.a).sqrt()
        return (2 * self.a * x + self.b) / (2 * v)

    def integral(self, x: D) -> D:
        if self.signed:
            return x * (self.b * x / 2 + self.c)
        if not self.a:
            if not self.b:
                return self.value(x) * x
            return 2 * self.value(x) ** 3 / (3 * self.b)
        # Integral of a quadratic radical by completing the square.
        h = self.b / (2 * self.a)
        k = self.c / self.a - h * h
        u = x + h
        r = max(ZERO, u * u + k).sqrt()
        area = u * r
        if k > EPS:
            area += k * (abs(u) + r).ln() * (1 if u >= 0 else -1)
            area -= k * k.sqrt().ln() * (1 if u >= 0 else -1)
        return area * self.a.sqrt() / 2

    def portion(self, x: D, y: D, limit: D) -> D:
        if not self.signed and limit <= 0:
            return ZERO
        h = limit if self.signed else limit * limit
        cuts = [x, *[t for t in roots(self.a, self.b, self.c - h) if x < t < y], y]
        return sum((v - u for u, v in pairwise(cuts) if self.value((v + u) / 2) < limit), ZERO)


def fit(at: Callable[[D], D], signed: bool = False) -> Poly:
    lo, mid, hi = at(ZERO), at(ONE / 2), at(ONE)
    a = 2 * (hi + lo - 2 * mid)
    if signed or abs(a) < EPS * max(ONE, lo, hi):
        a = ZERO
    return Poly(a, hi - lo - a, lo, signed)


@dataclass
class Span:
    start: D
    end: D
    poly: Poly
    site: int

    def at(self, s: D) -> D:
        return (s - self.start) / (self.end - self.start)


def envelope(p: Vector, q: Vector, right: list[Vector], lo: D, hi: D) -> list[Span]:
    # Each vertex is available everywhere. Add each perpendicular only
    # where the triangle's foot is on the edge. No tree or pairwise merge.
    def altitude2(x: Vector, a: Vector, b: Vector) -> D:
        # Pythagoras, keeping the division last. Blending the foot first
        # can make even a 52-digit constant miss an exact half-unit.
        d = squared(x, a)
        length = squared(a, b)
        adjacent = (length + d - squared(x, b)) / 2
        return (d * length - adjacent**2) / length

    sites = {}
    cuts = {ZERO, ONE}
    for i, vertex in enumerate(right):
        sites[2 * i] = (ZERO, ONE, fit(lambda t: squared(blend(p, q, t), vertex)))  # noqa: B023
    for i, (a, b) in enumerate(pairwise(right)):
        length = squared(a, b)
        if not length:
            continue
        start = (1 + (squared(p, a) - squared(p, b)) / length) / 2
        end = (1 + (squared(q, a) - squared(q, b)) / length) / 2
        if start == end:
            if not 0 < start < 1:
                continue
            low, high = ZERO, ONE
        else:
            low, high = sorted([-start / (end - start), (1 - start) / (end - start)])
            low, high = max(low, ZERO), min(high, ONE)
        if low < high:
            cuts.update([low, high])
            f = fit(lambda t: altitude2(blend(p, q, t), a, b))  # noqa: B023
            sites[2 * i + 1] = (low, high, f)
    for (x, y, f), (u, v, g) in combinations(sites.values(), 2):
        for t in roots(f.a - g.a, f.b - g.b, f.c - g.c):
            if max(x, u) < t < min(y, v):
                cuts.add(t)
    winners: list[tuple[D, D, int]] = []
    for x, y in pairwise(sorted(cuts)):
        if y - x < EPS:
            continue
        t = (x + y) / 2
        _, site = min((poly.value(t), i) for i, (a, b, poly) in sites.items() if a <= t <= b)
        if winners and winners[-1][2] == site:
            x = winners.pop()[0]
        winners.append((x, y, site))
    out = []
    for x, y, i in winners:
        poly = sites[i][2]
        g = poly if (x, y) == (ZERO, ONE) else fit(lambda t: poly.value((1 - t) * x + t * y) ** 2)  # noqa: B023
        out.append(Span(lo + (hi - lo) * x, lo + (hi - lo) * y, g, i))
    return out


def profile(field: int, left: Bank, right: Bank) -> list[Span]:
    if not left or (field != 2 and not right):
        raise ValueError("too_short")
    right = [] if field == 2 else orient(left, right)
    origin = left[0][0]
    signed = field in {1, 2}

    def values(bank: Bank) -> tuple[list[D], list[Vector]]:
        vertices: list[Vector] = []
        xy: list[Row] = []
        for p, z in bank:
            if chord(origin, p) > MAX:
                raise ValueError("too_short")
            if signed and z is None:
                raise ValueError("missing_height")
            value = (D(z if z is not None else 0),) if signed else tuple(map(D, project(origin, p)))
            if xy and p == xy[-1]:
                if vertices[-1] != value:
                    raise ValueError("too_short")
                continue
            xy.append(p)
            vertices.append(value)
        if len(vertices) < 2:
            raise ValueError("too_short")
        return stations(xy), vertices

    marks, a = values(left)
    b: list[Vector]
    if right:
        steps, b = values(right)
    else:
        steps = [ZERO, marks[-1]]
        b = [(ZERO,), (ZERO,)]
    if field == 3:
        return [span for (s, t), (p, q) in zip(pairwise(marks), pairwise(a)) for span in envelope(p, q, b, s, t)]

    def pos(line: list[Vector], station: list[D], fraction: D) -> Vector:
        s = fraction * station[-1]
        for i, (low, high) in enumerate(pairwise(station)):
            if s <= high:
                return blend(line[i], line[i + 1], (s - low) / (high - low))
        raise AssertionError(s)

    cuts = sorted({x / marks[-1] for x in marks} | {x / steps[-1] for x in steps})

    def read(t: D) -> D:
        p, q = pos(a, marks, t), pos(b, steps, t)
        return p[0] - q[0] if signed else squared(p, q)

    return [
        Span(x * marks[-1], y * marks[-1], fit(lambda t: read((1 - t) * x + t * y), signed), 0)  # noqa: B023
        for x, y in pairwise(cuts)
        if y - x > EPS
    ]


def summary(pieces: list[Span], limit: D, start: D = ZERO, end: D | None = None) -> dict[str, Any]:
    if end is None:
        end = pieces[-1].end
    if not ZERO <= start < end <= pieces[-1].end + 1:
        raise ValueError("too_short")
    end = min(end, pieces[-1].end)
    area = under = rate = ZERO
    walk: list[tuple[D, D]] = []
    for p in pieces:
        a, b = max(start, p.start), min(end, p.end)
        if b <= a:
            continue
        lo, hi = p.at(a), p.at(b)
        length = p.end - p.start
        f = p.poly
        if not walk:
            walk.append((a, f.value(lo)))
        if f.a and lo < -f.b / (2 * f.a) < hi:
            t = -f.b / (2 * f.a)
            walk.append((p.start + t * length, f.value(t)))
        walk.append((b, f.value(hi)))
        area += (f.integral(hi) - f.integral(lo)) * length
        under += f.portion(lo, hi, limit) * length
        rate = max(rate, abs(f.slope(lo, False)) / length, abs(f.slope(hi, True)) / length)
    return dict(
        length=end - start,
        mean=area / (end - start),
        share=under / (end - start),
        rate=rate,
        low=min(walk, key=lambda r: r[1]),
        high=max(walk, key=lambda r: r[1]),
        walk=walk,
    )
