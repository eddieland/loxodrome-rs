"""Euclidean measurements on unrounded survey ordinates."""

from math import sqrt

from kinds import Chain, Region, Vertex


def distance(a: Vertex, b: Vertex) -> float:
    """Plan distance in metres."""
    x, y = a.x_m - b.x_m, a.y_m - b.y_m
    return sqrt(x * x + y * y)


def cross(a: Vertex, b: Vertex, c: Vertex) -> float:
    """Twice signed triangle area."""
    return (b.x_m - a.x_m) * (c.y_m - a.y_m) - (b.y_m - a.y_m) * (c.x_m - a.x_m)


def same(a: Vertex, b: Vertex) -> bool:
    """Exact position equality, independent of source identity."""
    return a.x_m == b.x_m and a.y_m == b.y_m


def intersects(a: Vertex, b: Vertex, c: Vertex, d: Vertex) -> bool:
    """Closed finite segments, including collinear contact."""
    if max(a.x_m, b.x_m) < min(c.x_m, d.x_m) or max(c.x_m, d.x_m) < min(a.x_m, b.x_m):
        return False
    if max(a.y_m, b.y_m) < min(c.y_m, d.y_m) or max(c.y_m, d.y_m) < min(a.y_m, b.y_m):
        return False
    return cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0


def in_box(path: Chain, px: float, py: float, r: float) -> bool:
    """Feature box meets a closed square of radius r."""
    points = path.vertices
    if len(points) == 0:
        return False
    west, east = points[0].x_m, points[0].x_m
    south, north = points[0].y_m, points[0].y_m
    for p in points:
        west, east = min(west, p.x_m), max(east, p.x_m)
        south, north = min(south, p.y_m), max(north, p.y_m)
    return west <= px + r and east >= px - r and south <= py + r and north >= py - r


def ring_position(ring: Chain, x: float, y: float) -> int:
    """Return -1 outside, 0 on the border and 1 in the open interior."""
    vertices = ring.vertices
    side = -1
    a = vertices[-1]
    for b in vertices:
        determinant = (b.x_m - a.x_m) * (y - a.y_m) - (b.y_m - a.y_m) * (x - a.x_m)
        if (
            determinant == 0
            and min(a.x_m, b.x_m) <= x <= max(a.x_m, b.x_m)
            and min(a.y_m, b.y_m) <= y <= max(a.y_m, b.y_m)
        ):
            return 0
        if (a.y_m > y) != (b.y_m > y) and (determinant > 0) == (b.y_m > a.y_m):
            side = -side
        a = b
    return side


def position(region: Region, x: float, y: float) -> int:
    """Respect inner boundaries too."""
    shell = ring_position(region.shell, x, y)
    if shell != 1:
        return shell
    for hole in region.holes:
        side = ring_position(hole, x, y)
        if side >= 0:
            return -side
    return 1


def edges(region: Region) -> list[tuple[Vertex, Vertex]]:
    """Each edge of each ring, including its closing edge."""
    rings = [region.shell]
    for hole in region.holes:
        rings.append(hole)
    segments: list[tuple[Vertex, Vertex]] = []
    for ring in rings:
        vertices = ring.vertices
        a = vertices[-1]
        for b in vertices:
            if not same(a, b):
                segments.append((a, b))
            a = b
    return segments


def fraction(a: Vertex, b: Vertex, c: Vertex, d: Vertex) -> float:
    """Position of a nonparallel segment intersection along AB, or -1."""
    first, last = cross(c, d, a), cross(c, d, b)
    if first == last or first * last > 0 or cross(a, b, c) * cross(a, b, d) > 0:
        return -1.0
    return first / (first - last)


def covers_segment(area: Region, a: Vertex, b: Vertex) -> bool:
    """A segment cannot change sides between consecutive boundary intersections."""
    cuts = [0.0, 1.0]
    for c, d in edges(area):
        t = fraction(a, b, c, d)
        if 0 < t < 1:
            cuts.append(t)
    order = sorted(cuts)
    for start, end in zip(order, order[1:]):
        mid = (start + end) / 2
        if start != end and position(area, a.x_m + mid * (b.x_m - a.x_m), a.y_m + mid * (b.y_m - a.y_m)) < 0:
            return False
    return True


def section(region: Region, x: float) -> list[float]:
    """Even-odd vertical intervals at a non-vertex station."""
    heights: list[float] = []
    for a, b in edges(region):
        if (a.x_m < x) != (b.x_m < x):
            heights.append(a.y_m + (x - a.x_m) * (b.y_m - a.y_m) / (b.x_m - a.x_m))
    return sorted(heights)


def overlap(first: Region, second: Region) -> float:
    """Between consecutive vertex or crossing x values, overlap height is linear."""
    left, right = edges(first), edges(second)
    cuts: list[float] = []
    for a, b in left:
        cuts.append(a.x_m)
        for c, d in right:
            t = fraction(a, b, c, d)
            if 0 < t < 1:
                cuts.append(a.x_m + t * (b.x_m - a.x_m))
    for p, _q in right:
        cuts.append(p.x_m)
    order = sorted(cuts)
    area = 0.0
    for lo, hi in zip(order, order[1:]):
        if lo == hi:
            continue
        x = (lo + hi) / 2
        u, v = section(first, x), section(second, x)
        i, j = 0, 0
        while i < len(u) and j < len(v):
            height = min(u[i + 1], v[j + 1]) - max(u[i], v[j])
            area += (hi - lo) * max(0.0, height)
            if u[i + 1] < v[j + 1]:
                i += 2
            else:
                j += 2
    return area


def ring_area(ring: Chain) -> float:
    """Unsigned area of one simple ring in square metres."""
    points = ring.vertices
    total = 0.0
    for a, b in zip(points, points[1:]):
        total += cross(points[0], a, b)
    return abs(total) / 2


def area_m2(area: Region) -> float:
    """Net area in square metres."""
    size = ring_area(area.shell)
    for hole in area.holes:
        size -= ring_area(hole)
    return size
