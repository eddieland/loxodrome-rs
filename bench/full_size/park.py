"""Write an invented country, one table and one hundred-row district at a time."""

import argparse
import json
import math
import random
from collections.abc import Iterator
from pathlib import Path
from typing import Any

Row = dict[str, Any]
# Count, id prefix. Table order is also the order in which the engine opens JSON.
TABLES = {
    "chute": (4, "C"),
    "corner": (2, "K"),
    "net": (2, "N"),
    "path": (10, "W"),
    "pit": (4, "A"),
    "post": (36, "P"),
    "property": (0, "X"),
    "sign": (30, "S"),
    "slide": (2, "L"),
    "verge": (10, "V"),
}
UNITS = {
    "net": {"tested_with": "kg"},
    "pit": {"depth": "mm"},
    "sign": {key: "mm" for key in ("mount", "letter", "panel", "setback", "footing")},
    "verge": {key: "mm" for key in ("depth", "drain", "hedge")},
    "path": {key: "mm" for key in ("width", "step", "headroom", "lip")},
}


def district_count(size: int) -> int:
    """Count complete districts across the requested sizes and the larger stress probes."""
    if size % 100 or not 100 <= size <= 35_000_000:
        raise ValueError("give a multiple of 100 through thirty-five million")
    return size // 100


def faults(districts: int, night: int) -> dict[int, str]:
    """Six independent failures per million, one in the first hundred thousand."""
    return {
        d: f"{rule}/{prefix}{d:06}00"
        for start in range(0, districts, 10000)
        for offset, rule, prefix in [
            (3 + night, "sign.mount", "S"),
            (1163, "net.tested", "N"),
            (3561, "pit.size", "A"),
            (5201, "path.width", "W"),
            (7426, "verge.depth", "V"),
            (9912, "chute.crossings", "C"),
        ]
        if (d := start + offset) < districts
    }


def origin(d: int, seed: int) -> tuple[int, int]:
    """Eighty compact districts and twenty isolated ones per town, over about 1100 by 880 km."""
    town, block = divmod(d, 100)
    # Permute the thousand sites so even the small map spans the country.
    town = (town * 337 + seed) % 1000
    x, y = (town % 40 - 20) * 250_000_000, (town // 40 - 12) * 320_000_000
    # Beyond the main sweep put each additional country-width strip
    # to the east. Keep all original sites unchanged.
    x += (d // 100000) * 10000000000
    if block < 80:
        return x + block % 8 * 7_000_000, y + block // 8 * 1_300_000
    return x + block % 5 * 42_000_000, y + (block // 5 - 15) * 60_000_000


def changed(d: int) -> tuple[str, int]:
    """One row per hundred. Include both a repair and a new breach."""
    if d % 10000 in (3, 4):
        return "sign", 0
    return ("sign", "post", "path", "verge", "pit", "net", "chute")[d % 7], 1


def rows(kind: str, d: int, seed: int, night: int, fault: str, edits: bool = False) -> Iterator[Row]:
    """Draw a branching trail with signposts, planted beds and two play areas."""
    x, y = origin(d, seed)
    count, prefix = TABLES[kind]
    tag = f"{d:06}"

    def key(p: str, i: int) -> str:
        return f"{p}{tag}{i:02}"

    def box(a: int, b: int, u: int, v: int) -> Row:
        return {"shell": [[a, b], [a + u, b], [a + u, b + v], [a, b + v]]}

    for i in range(count):
        edit = night and changed(d) == (kind, i)
        if edits and not edit:
            continue
        name = key(prefix, i)
        bad = fault.endswith("/" + name)
        row: Row = {"id": name}
        # Two branches per stage, with junctions after stages 1 and 3.
        trail = i % 10
        start = x + (trail // 2) * 1_200_000
        side = 1 if trail % 2 else -1
        lane = y + side * 160_000
        if kind == "path":
            rng = random.Random(seed * 1_000_003 + 10 * d + i)
            n = rng.randint(10, 200 if rng.randrange(5) == 0 else 40)
            wiggle = rng.randint(10000, 35000)
            line = []
            for j in range(n):
                t = j / (n - 1)
                bend = math.sin(math.pi * (t + i // 2) / 2) ** 2
                offset = round(160000 * bend + wiggle * math.sin(4 * math.pi * t))
                line.append([start + round(t * 1_200_000), y + side * offset])
            if edit:
                line[n // 2][1] += 500
            ahead = [] if i >= 8 else [i + 2] if i // 2 % 2 == 0 else [i + 2 - i % 2, i + 3 - i % 2]
            row.update(
                geometry=line,
                ahead=[key("W", j) for j in ahead],
                width=1199 if bad else rng.randint(1600, 2200),
                step=rng.randint(0, 15),
                headroom=3000,
                lip=5,
                grade=rng.randint(0, 6),
                camber=2,
            )
        elif kind == "verge":
            row.update(
                geometry=box(start + 150000, lane + side * 110000, 900000, side * 36000),
                beside=key("W", i),
                depth=99 if bad else 350 + edit,
                drain=25,
                hedge=700,
            )
        elif kind == "sign":
            row.update(
                geometry=[start + (1 + i // 10) * 300000, lane + side * 40000 + edit * 500],
                path=key("W", trail),
                post=key("P", i + 2),
                mount=899 if bad else 1400,
                panel=600,
                setback=800,
                footing=450,
                faces=2,
            )
            if (i + d) % 10:
                row["letter"] = 50
        elif kind == "post":
            if 2 <= i < 32:
                j = i - 2
                pos = [x + j % 10 // 2 * 1200000 + (1 + j // 10) * 300000, y + (1 if j % 2 else -1) * 200000]
            elif i < 2:
                pos = [x + 60000 + i * 400000 + edit * 300, y + 500000]
            else:
                pos = [x + 1200000 + i * 15000, y + 430000]
            row.update(geometry=pos, age_group="all")
        elif kind == "corner":
            row["part_of"] = None if not i else key("K", 0)
        elif kind in ("slide", "net"):
            # About 1 m apart, with a shared support halfway between.
            row.update(
                geometry=[
                    [x + i * 400000 + 5000 * j, y + 500000 + (4522 if kind == "slide" else -4522)] for j in range(25)
                ],
                posts=[key("P", i)],
                corner=key("K", 1),
                age_group="all",
            )
            if kind == "net":
                row["tested_with"] = 199 if bad else 250 + edit
        else:
            a, b = x + 220000 + (i // 2) * 400000, y + 500000
            if kind == "pit":
                row.update(
                    geometry=box(
                        a + (0 if i % 2 else 60000) - 10000,
                        b + (60000 if i % 2 else 0) - 10000,
                        10000 if bad else 20000,
                        20000,
                    ),
                    depth=350 + edit,
                )
            elif kind == "chute":
                z = 3400 + edit if i % 2 else 2500 if bad else 100
                row.update(
                    geometry=[[a, b + j * 5000, z] if i % 2 else [a + j * 5000, b, z] for j in range(-12, 13)],
                    into=key("A", i),
                    corner=key("K", 1),
                    is_wet=not i % 2,
                    staffed=True,
                    has_rail=True,
                )
        yield row


def generate(path: Path, size: int, seed: int, night: int, edits: bool) -> None:
    """Stream a snapshot or just the replacements. Save the independent answer beside it."""
    districts = district_count(size)
    planted = faults(districts, night)
    encode = json.JSONEncoder(separators=(",", ":")).encode
    with path.open("w", encoding="ascii") as out:
        out.write(encode({"crs": "OGC:CRS84", "units": UNITS})[:-1])
        for kind in TABLES:
            out.write(f',"{kind}":[')
            sep = ""
            for d in range(districts):
                for row in rows(kind, d, seed, night, planted.get(d, ""), edits):
                    out.write(sep + encode(row))
                    sep = ",\n"
            out.write("]")
        out.write("}\n")
    oracle(path, districts, planted)


def oracle(path: Path, districts: int, planted: dict[int, str]) -> None:
    """Write exact keys and gap count without consulting any rule."""
    expected = [
        key + ("@C" + key.split("/C")[1][:-2] + "01#12" if key.startswith("chute.") else "") for key in planted.values()
    ]
    path.with_suffix(".expected").write_text(json.dumps({"keys": sorted(expected), "missing": districts * 3}) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("size", type=int)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--second", action="store_true")
    parser.add_argument("--edit", action="store_true")
    args = parser.parse_args()
    generate(args.path, args.size, args.seed, int(args.second or args.edit), args.edit)
