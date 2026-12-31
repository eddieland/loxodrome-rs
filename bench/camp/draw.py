"""An invented campsite for the rules beside it. The same numbers give the same map.

python bench/camp/draw.py 4000 > camp.json
"""

import json
import random
import sys

COLUMNS = 60
# Nanodegrees near the equator.
METER = 8_993
Row = dict[str, object]


def draw(plots: int, seed: int = 7) -> dict[str, object]:
    """Plots of 9 m in rows, with a path below each row and trees in clumps."""
    some = random.Random(seed)
    rows: dict[str, list[Row]] = {name: [] for name in ("plot", "tent", "tree", "fire", "lamp", "tap", "path", "fence")}

    def add(kind: str, geometry: object, **values: object) -> None:
        rows[kind].append({"id": f"{kind}-{len(rows[kind])}", "geometry": geometry, **values})

    def at(east: float, north: float) -> list[int]:
        return [round(east * METER), round(north * METER)]

    for number in range(plots):
        west, south = number % COLUMNS * 10, number // COLUMNS * 14
        border = [at(west, south), at(west + 9, south), at(west + 9, south + 9), at(west, south + 9)]
        add("plot", {"shell": border}, most=some.choice([1, 2, 3]))
        for _ in range(some.choice([0, 1, 1, 2, 3])):
            place = at(west + some.uniform(-0.5, 9.5), south + some.uniform(0.5, 8.5))
            add("tent", place, plot=f"plot-{number}", sleeps=some.choice([1, 2, 2, 4, None]))
        for _ in range(some.choice([0, 0, 1, 2, 6])):
            height = some.choice([None, some.randrange(2_000, 25_000)])
            add("tree", at(west + some.uniform(0, 9), south + some.uniform(-3, 9)), height=height)
        if some.random() < 0.15:
            add("fire", at(west + 4.5, south + 4.5))
        if some.random() < 0.3:
            add("lamp", at(west + some.uniform(0, 9), south - 1))
        if some.random() < 0.04:
            add("tap", at(west, south - 1), tested=some.choice([None, some.randrange(45)]))
        if number % 5 == 0:
            corners = [at(west + step * 5, south - 2.5 + some.uniform(-0.8, 0.8)) for step in range(11)]
            add("path", corners, width=some.choice([900, 1_200, 1_500, 2_000]))
        if number % 20 == 0:
            add("fence", [at(west, south - 4), at(west + 90, south - some.choice([4, 4, 1]))])
    return {"crs": "OGC:CRS84", "units": {"tree": {"height": "mm"}, "path": {"width": "mm"}}, **rows}


if __name__ == "__main__":
    json.dump(draw(int(sys.argv[1])), sys.stdout, separators=(",", ":"))
