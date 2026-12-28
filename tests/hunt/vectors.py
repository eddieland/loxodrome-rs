"""A stdlib-only subset that can run while the other hosts build."""

import argparse
import json
from collections.abc import Iterator
from random import Random
from typing import Any

from . import earth as e
from . import plane as p


def surveys(n: int) -> Iterator[tuple[list[e.Row], list[e.Row]]]:
    yield [(0, 0), (742, 996)], [(341, 479), (341, 480)]
    yield [(0, 0), (10, 0)], [(4, -1), (5, 3), (4, -2)]
    # A hole, a retraced bridge, a doubled shell and a bow tie.
    a, b, c, d = (0, 0), (5000, 0), (5000, 5000), (0, 5000)
    u, v, w, z = (1000, 1000), (4000, 1000), (4000, 4000), (1000, 4000)
    for loop in [[a, b, c, d, a, u, v, w, z, u], [a, b, c, d, a, b, c, d], [a, c, b, d]]:
        for start in [(2500, 2500), u, (200, 600)]:
            yield loop, [start, (6000, 2500)]
    dice = Random(481)
    for i in range(n):
        # At 60 degrees an east step is ~56 µm, close to the return
        # tolerance. Use stretches from a single step to a few metres.
        y = dice.choice([0, 60 * 10**9, -60 * 10**9])
        x = dice.choice([0, 179 * 10**9, -179 * 10**9])
        size = dice.choice([1, 2, 200, 10000])

        def path(n: int, x: int = x, y: int = y, scale: int = size) -> list[e.Row]:
            return [(x + dice.randint(0, 4) * scale, y + dice.randint(0, 4) * scale) for _ in range(n)]

        left, right = path(3 + i % 5), path(2 + i % 4)
        if min(len(set(left)), len(set(right))) >= 2:
            yield left, right


def cases(n: int) -> Iterator[dict[str, Any]]:
    for a, b in surveys(n):
        # Ring and first line have the same plane. Compare exact counts
        # and boundary inclusion, even for area zero.
        ring = len(set(a)) >= 3
        one, two = [p.points([e.project(a[0], q) for q in line]) for line in (a, b)]
        rows: dict[str, Any] = {
            "crs": "OGC:CRS84",
            "line": [{"id": name, "plan": [[*v, 0] for v in route]} for name, route in zip("AB", (a, b))],
        }
        if ring:
            rows["ring"] = [{"id": "R", "plan": {"shell": a}}]
        yield dict(
            rows=rows,
            hits=len(p.contacts(one, two)),
            own=bool(p.own(one)),
            distance=float(p.decimal(p.distance2(one, two)).sqrt()),
            area=float(p.area(one) / 10**12) if ring else None,
            holds=p.holds(one, two[0]) if ring else False,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--long", action="store_true")
    for case in cases(5000 if parser.parse_args().long else 90):
        print(json.dumps(case))
