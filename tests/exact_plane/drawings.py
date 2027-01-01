"""Deterministic JSON lines. Coordinates are already in micrometres."""

import json

KM = 10**9
EDGE = 500 * KM
REACH = 20 * KM
STEPS = (1, 2, 3, 10, 1000, 25400, KM, REACH)


def local(r):
    # Counted rows first. Separate example probes may be finer than a count.
    yield "leg", dict(line=[(0, 0), (r, 0)], p=(0, r), limit=r)
    if 16 * r <= REACH:

        def counts(*points):
            return [(x * r, y * r) for x, y in points]

        for name, other in [
            ("touch", [(4, 0), (4, 2)]),
            ("overlap", [(6, 0), (2, 0)]),
            ("contained", [(1, 0), (3, 0)]),
            ("end", [(2, 2), (2, 0), (3, 2)]),
            ("oblique", [(0, -1), (1, 1)]),
            ("close", [(0, -1), (1, 3), (0, -2)]),
            ("parallel", [(0, 1), (4, 1)]),
        ]:
            yield name, dict(line=counts((0, 0), (4, 0)), other=counts(*other))
        for name, line, p in [
            ("tie", [(0, 0), (0, 8), (6, 8), (6, 0)], (3, 1)),
            ("bend", [(0, 0), (4, 0), (4, 4)], (4, 4)),
            ("foot", [(0, 0), (2, 1)], (0, 1)),
            ("half", [(0, 0), (1, 1)], (0, 1)),
            ("tip", [(0, 0), (1, 0)], (2, -1)),
            ("return", [(0, 0), (1, 0), (0, 0)], (0, 0)),
            ("repeat", [(0, 0), (1, 0), (1, 0), (1, -1)], (1, 0)),
            ("fold", [(0, 0), (4, 0), (1, 0), (3, 0)], (2, 0)),
            ("loop", [(0, 0), (4, 4), (0, 4), (4, 0)], (2, 2)),
            ("right", [(0, 0), (3, 4), (7, 1)], (1, 1)),
            ("straight", [(0, 0), (1, 1), (3, 3)], (1, 1)),
        ]:
            yield name, dict(line=counts(*line), p=counts(p)[0])
        for x, y in [(0, 0), (0, 4), (1, 2), (2, 2), (3, 2), (3, 3), (7, 2)]:
            yield (
                f"shed{x}{y}",
                dict(
                    rings=[counts((a, a), (b, a), (b, b), (a, b), (a, a)) for a, b in [(0, 6), (2, 4)]],
                    p=counts((x, y))[0],
                ),
            )
    for delta in (-1, 0, 1):
        for limit in sorted({r, 1_000_000, REACH}):
            d = limit + delta
            yield f"limit{limit}/{delta}", dict(line=[(0, 0), (1, 0)], p=(0, d), limit=limit)
        if 16 * r <= REACH:
            for factor in (1, 2, 3, 4):
                d = r * factor + delta
                yield f"offset{factor}/{delta}", dict(line=[(0, 0), (10 * r, 0), (2 * r, d)])
                yield f"run{factor}/{delta}", dict(line=[(0, 0), (10 * r, 0), (10 * r - d, 1)])
                yield (
                    f"pin{factor}/{delta}",
                    dict(line=[(0, 0), (0, 10 * r), (2 * r + d, 10 * r), (2 * r + d, 0)], p=(r + d, 0)),
                )
            yield f"miss{delta}", dict(line=[(0, 0), (4 * r, 0)], other=[(2 * r, delta), (2 * r, 3 * r)])
            yield (
                f"walk{delta}",
                dict(line=[(0, 0), (4 * r, 0), (4 * r, 5 * r)], p=(r, 0), q=(4 * r, 3 * r), at=4 * r + delta),
            )


def drawings():
    for r in STEPS:
        for name, data in local(r):
            for sign in (0, 1, -1):
                coords = []

                def collect(v):
                    if isinstance(v, tuple):
                        coords.extend(v)
                    elif isinstance(v, list):
                        for item in v:
                            collect(item)

                for v in data.values():
                    collect(v)
                offset = sign * ((EDGE - max(sign * x for x in coords)) // r * r)

                def move(v):
                    if isinstance(v, tuple):
                        return [x + offset for x in v]
                    if isinstance(v, list):
                        return [move(item) for item in v]
                    return v

                yield dict(
                    id=f"{name}:{r}:{sign}",
                    resolution=r,
                    counted=all(x % r == 0 for x in coords),
                    **{k: move(v) for k, v in data.items()},
                )


if __name__ == "__main__":
    for drawing in drawings():
        print(json.dumps(drawing))
