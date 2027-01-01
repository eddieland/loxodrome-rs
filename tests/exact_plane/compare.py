"""Compare JSON lines in generator order, retaining every differing reading."""

import json
import sys
from collections import Counter
from fractions import Fraction as Q
from functools import cache
from math import isqrt

import plane as m
from drawings import REACH, drawings


def binary(bits: int) -> Q:
    """Decode a finite IEEE binary64 directly to a rational."""
    exponent = (bits >> 52) & 2047
    if exponent == 2047:
        raise ValueError("non-finite answer")
    mantissa = bits % (1 << 52) + (int(bool(exponent)) << 52)
    return (-1 if bits >> 63 else 1) * mantissa * Q(2) ** (max(1, exponent) - 1075)


def small(x: Q) -> tuple[Q, Q]:
    # Alternating atan series on [0, 1/2]. Adjacent partial sums bracket it.
    assert 0 <= x <= Q(1, 2)
    lo = sum((-1) ** i * x ** (2 * i + 1) / (2 * i + 1) for i in range(40))
    return lo, lo + x**81 / 81


a, b = small(Q(1, 5))
c, d = small(Q(1, 239))
PI = (16 * a - 4 * d, 16 * b - 4 * c)  # Machin's identity


@cache
def angle(y: int, x: int) -> m.Bounds:
    """Bounds on degrees for atan2(y,x) in (-180,180]."""
    if not y:
        v = 180 if x < 0 else 0
        return v, v
    if y < 0:
        lower, upper = angle(-y, x)
        return -upper, -lower
    if x < 0:
        lower, upper = angle(y, -x)
        return 180 - upper, 180 - lower
    if y > x:
        lower, upper = angle(x, y)
        return 90 - upper, 90 - lower
    if 2 * y > x:
        lower, upper = angle(x - y, x + y)
        return 45 - upper, 45 - lower
    lower, upper = small(Q(y, x))
    return 180 * lower / PI[1], 180 * upper / PI[0]


def pin(point: m.Point) -> list[int]:
    return [(x + Q(1, 2)) // 1 for x in point]


def compare(row: dict, out: dict) -> list[tuple[str, str, str, str]]:
    differences = []

    def check(key: str, want: object, got: object, weight: str = "decision") -> None:
        if want != got:
            differences.append((weight, key, str(want), str(got)))

    def number(key: str, bounds: m.Bounds | None, bits: int | None, threshold: int | None = None) -> None:
        if bits is None or bounds is None:
            check(key, bounds, bits)
            return
        lo, hi = bounds
        value = binary(bits)
        if lo <= value <= hi:
            return
        weight = "reading"
        if threshold is not None and lo <= threshold < hi:
            raise ArithmeticError("refine bounds before deciding a limit")
        if threshold is not None and (hi <= threshold) != (value <= threshold):
            weight = "limit"
        if key == "turn" and (value <= -180 or value > 180 or (lo > 0) != (value > 0) or (hi < 0) != (value < 0)):
            weight = "decision"
        if key == "turn" and abs(value) == 180 and -180 < lo <= hi < 180:
            weight = "decision"
        if key == "before" and any(w == "decision" and k == "foot station" for w, k, _, _ in differences):
            weight = "decision"
        check(key, lo if lo == hi else f"[{lo}, {hi}]", value, weight)

    def station(key: str, s: m.Scalar, p: m.Point, got: list | None) -> None:
        if got is None:
            check(key, (s, p), None)
            return
        i, bits, xy = got
        check(key, pin(p), xy)
        observed = i + binary(bits)
        check(key + " station", s, observed, "reading" if abs(observed - s) < Q(1, 2**50) else "decision")

    r = row["resolution"]
    room = isqrt(2 * (r + 1) ** 2) + 1
    check("room", room, out["room"])
    check("tie", 2 * room, out["tie"])
    p = tuple(row.get("p", ()))
    if "rings" in row:
        check("inside", m.inside(row["rings"], p), out["inside"])
        return differences
    line = list(map(tuple, row["line"]))
    number("length", m.length(line), out["length"], r if row["id"].startswith(("leg:", "short:")) else None)
    exact_own = [pin(v) for v in m.own(line)]
    allowed = [pin(v) for v in m.own(line, room)]
    check(
        "own",
        allowed,
        out["own"],
        "unclear"
        if len(line) == 3 and line[0] == line[2] and out["own"] == [list(line[0]), list(line[1])]
        else "decision",
    )
    check("retrace", exact_own, allowed, "allowed")
    turns = list(m.turns(line))
    check("corners", [list(v) for v, _ in turns], [v for v, _ in out["turns"]])
    for (_, pair), (_, bits) in zip(turns, out["turns"], strict=False):
        number("turn", angle(*pair), bits, 90)
    if "other" in row:
        hits = m.crossings(line, row["other"])
        check("count", len(hits), len(out["crossings"]))
        for (s, v), got in zip(hits, out["crossings"], strict=False):
            station("cross", s, v, got)
    if p:
        dist = m.distance2(line[0], p)
        number("distance", m.root(dist), out["distance"], row.get("limit"))
        far = dist > REACH**2
        z = m.cross(m.sub(line[1], line[0]), m.sub(p, line[0]))
        lower, upper = m.root(Q(z * z, m.distance2(*line[:2])))
        number("left", None if far else ((-upper, -lower) if z < 0 else (lower, upper)), out["left"], 0)
        f = m.nearest(line, p)
        number("gap", None if far and f.distance2 > REACH**2 else m.root(f.distance2), out["gap"], row.get("limit"))
        if far:
            for k in ("foot", "pin", "before"):
                check(k, None, out[k])
        else:
            station("foot", f.station, f.point, out["foot"])
            chosen = pin(m.nearest(line, p, 2 * room).point)
            check("pin", chosen, out["pin"])
            check("band", pin(f.point), chosen, "allowed")
            number("before", m.length(m.stretch(line, 0, f.station)), out["before"])
        if "q" in row:
            short = len(line) == 2
            number("stretch", m.length(m.between(line, p, tuple(row["q"]))), out["stretch"], 1 if short else 6 * r)
            # Walk probes are axis-aligned, east then north.
            t = row["at"]
            x, y = line[0]
            expected = list(line[1]) if short else [x + min(t, 4 * r), y + max(0, t - 4 * r)]
            snap = "decision"
            if short and out["at"] == list(line[0]):
                snap = "unclear"
            elif out["at"] == list(line[1]) and abs(t - 4 * r) <= 1:
                snap = "allowed"
            check(
                "at",
                expected,
                out["at"],
                snap,
            )
    return differences


def main() -> None:
    counts = Counter()
    n = counted = 0
    for row, line in zip(drawings(), sys.stdin, strict=True):
        out = json.loads(line)
        if row["id"] != out["id"]:
            raise ValueError(row["id"])
        n += 1
        counted += row["counted"]
        for weight, key, want, got in compare(row, out):
            counts[weight, key] += 1
            print(json.dumps(dict(weight=weight, field=key, drawing=row, exact=want, engine=got)))
    print(n, counted, counts, file=sys.stderr)
    if any(w in ("decision", "limit") for w, k in counts):
        sys.exit(1)


if __name__ == "__main__":
    main()
