"""Exhaustive rational tests on the grid. Coordinates and distances in µm."""

from decimal import Decimal as D
from fractions import Fraction as Q
from itertools import combinations, pairwise

from .earth import Row

Point = tuple[Q, Q]
Line = list[Point]
Edge = tuple[Point, Point]


def points(rows: list[Row]) -> Line:
    return [(Q(x), Q(y)) for x, y in rows]


def decimal(x: Q) -> D:
    return D(x.numerator) / D(x.denominator)


def sq(a: Point, b: Point) -> Q:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def part(a: Point, b: Point, t: Q) -> Point:
    return a[0] * (1 - t) + b[0] * t, a[1] * (1 - t) + b[1] * t


def fraction(a: Point, b: Point, p: Point) -> Q | None:
    if a == b:
        return Q(0) if a == p else None
    i = int(a[0] == b[0])
    t = (p[i] - a[i]) / (b[i] - a[i])
    return t if part(a, b, t) == p else None


def intersection(a: Point, b: Point, c: Point, d: Point) -> set[Q]:
    """Solve for the common abscissa of two graphs, including verticals."""

    def slope(p: Point, q: Point) -> Q | None:
        return None if p[0] == q[0] else (q[1] - p[1]) / (q[0] - p[0])

    m, n = slope(a, b), slope(c, d)
    if m == n or a == b or c == d:
        candidates = [a, b, c, d]
    elif m is None:
        assert n is not None
        candidates = [(a[0], c[1] + n * (a[0] - c[0]))]
    elif n is None:
        candidates = [(c[0], a[1] + m * (c[0] - a[0]))]
    else:
        x = (c[1] - a[1] + m * a[0] - n * c[0]) / (m - n)
        candidates = [(x, a[1] + m * (x - a[0]))]
    out = set()
    for p in candidates:
        t, u = fraction(a, b, p), fraction(c, d, p)
        if t is not None and u is not None and 0 <= t <= 1 and 0 <= u <= 1:
            out.add(t)
    return out


def foot(a: Point, b: Point, p: Point) -> Q:
    """Recover the fraction from the three squared side lengths."""
    if a == b:
        return Q(0)
    return (1 + (sq(a, p) - sq(b, p)) / sq(a, b)) / 2


def side(a: Point, b: Point, p: Point) -> D | None:
    if a == b:
        return None
    h = part(a, b, foot(a, b, p))
    # Compare the point with the graph at the same x.
    if a[0] == b[0]:
        left = (p[0] < a[0]) == (a[1] < b[1])
    else:
        y = part(a, b, (p[0] - a[0]) / (b[0] - a[0]))[1]
        left = (p[1] > y) == (a[0] < b[0])
    return decimal(sq(p, h)).sqrt() * (1 if left else -1)


def edges(line: Line, ring: bool = False) -> list[Edge]:
    return list(pairwise(line + line[:1] if ring or len(line) == 1 else line))


def nearest(p: Point, line: Line, ring: bool = False, *, display: bool = False) -> tuple[Q, int, Q]:
    candidates = []
    for i, (a, b) in enumerate(edges(line, ring)):
        t = max(Q(0), min(Q(1), foot(a, b, p)))
        candidates.append((sq(part(a, b, t), p), i, t))
    best = min(candidates)
    if display:
        # Stay off the cutoff where sqrt(d) = sqrt(best) + 320.
        for d, i, t in candidates:
            extra = d - best[0] - 320**2
            side = extra**2 - 4 * 320**2 * best[0]
            assert extra < 0 or side != 0, "move the test point off the display cutoff"
            if extra < 0 or side < 0:
                return d, i, t
    return best


def holds(ring: Line, p: Point) -> bool:
    # Signed winding number by counting upward-ray intersections.
    winding = 0
    for a, b in edges(ring, True):
        t = fraction(a, b, p)
        if t is not None and 0 <= t <= 1:
            return True
        if min(a[0], b[0]) <= p[0] < max(a[0], b[0]):
            cut = part(a, b, (p[0] - a[0]) / (b[0] - a[0]))
            if cut[1] > p[1]:
                winding += 1 if b[0] > a[0] else -1
    return bool(winding % 2)


def area(ring: Line) -> Q:
    """Green's theorem. Cancel double edges, orient each surviving
    fragment with fill on the left and integrate x dy on the boundary.
    """
    boundary: set[Edge] = set()
    all_edges = edges(ring, True)
    for a, b in all_edges:
        cuts = {Q(0), Q(1)}
        for c, d in all_edges:
            cuts.update(intersection(a, b, c, d))
        for low, r in pairwise(sorted(cuts)):
            p, q = sorted([part(a, b, low), part(a, b, r)])
            if p != q:
                boundary.symmetric_difference_update([(p, q)])
    total = Q(0)
    for a, b in boundary:
        if a[1] == b[1]:
            continue
        # Find the next boundary to the left. The midpoint avoids
        # corners on this fragment. A horizontal test can hit another vertex.
        x, y = part(a, b, Q(1, 2))
        left = []
        for c, d in boundary:
            if c[1] != d[1] and min(c[1], d[1]) <= y <= max(c[1], d[1]):
                u = part(c, d, (y - c[1]) / (d[1] - c[1]))[0]
                if u < x:
                    left.append(u)
            elif c[1] == d[1] == y and max(c[0], d[0]) < x:
                left.append(max(c[0], d[0]))
        inside = holds(ring, ((x + max(left)) / 2, y)) if left else False
        total += x * abs(b[1] - a[1]) * (1 if inside else -1)
    return total


def contacts(one: Line, other: Line, closed: bool = False, border: bool = False) -> list[tuple[int, Q]]:
    hits = set()
    for i, (a, b) in enumerate(edges(one, closed)):
        for c, d in edges(other, border):
            for t in intersection(a, b, c, d):
                j = i
                if t in (0, 1):
                    j = (i + int(t)) % len(one)
                    while j and one[j] == one[j - 1]:
                        j -= 1
                    if closed and all(p == one[0] for p in one[j:]):
                        j = 0
                    t = Q(0)
                hits.add((j, t))
    return sorted(hits)


def own(line: Line, closed: bool = False, drift: int = 100) -> list[Point]:
    runs = [(a, b) for a, b in edges(line, closed) if a != b]
    hits = set()
    for (i, (a, b)), (j, (c, d)) in combinations(enumerate(runs), 2):
        seam = (closed or line[0] == line[-1]) and i == 0 and j == len(runs) - 1

        def back(x: Point, o: Point, y: Point) -> bool:
            if sq(o, y) > sq(o, x):
                x, y = y, x
            t = foot(o, x, y)
            q = part(o, x, t)
            return t > 0 and (y == q or (sq(o, q) > drift**2 and sq(y, q) <= drift**2))

        if j == i + 1 and back(a, b, d):
            hits.add((i, Q(1), b))
        if seam and back(c, d, b):
            hits.add((0, Q(0), a))
        if j != i + 1 and not seam:
            for t in intersection(a, b, c, d):
                hits.add((i, t, part(a, b, t)))
    return list(dict.fromkeys(p for _, _, p in sorted(hits)))


def distance2(one: Line, other: Line, closed: bool = False, border: bool = False) -> Q:
    if contacts(one, other, closed, border):
        return Q(0)
    if (closed and holds(one, other[0])) or (border and holds(other, one[0])):
        return Q(0)
    return min([nearest(p, one, closed)[0] for p in other] + [nearest(p, other, border)[0] for p in one])


def nearby(subject: str | None, one: Line, rows: dict[str, Line], radius: Q) -> list[str]:
    if radius < 0:
        return []
    distances = sorted((distance2(one, q), name) for name, q in rows.items() if name != subject)
    return [name for d, name in distances if d <= radius**2]
