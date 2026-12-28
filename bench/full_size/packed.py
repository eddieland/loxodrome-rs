"""An example packed exporter, straight from the district generator."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from struct import pack
from typing import BinaryIO

from bench.full_size.park import TABLES, UNITS, Row, faults, oracle, rows


def string(value: str) -> bytes:
    """Length-prefixed UTF-8."""
    data = value.encode()
    return pack("<I", len(data)) + data


def table(out: BinaryIO, schema: Row, kind: str, source: Iterator[Row]) -> None:
    """Convert these integral inventory measurements and CRS84 plans to base units."""
    kinds = schema["kinds"]
    layout = next(item for item in kinds if item["name"] == kind)
    fields = sorted(
        (p for k in kinds if k["name"] in [kind, *layout["is"]] for p in k["properties"] if not p["reverse_of"]),
        key=lambda p: p["number"],
    )
    units = UNITS.get(kind, {})
    factors = {p["name"]: schema["quantities"][p["type"]][units[p["name"]]] for p in fields if p["name"] in units}
    tag = bytes([layout["number"]])
    block = bytearray(tag)
    count = 0
    for row in source:
        if count == 8192 or len(block) > 1 << 20:
            out.write(pack("<I", len(block)))
            out.write(block)
            block = bytearray(tag)
            count = 0
        count += 1
        block += string(row["id"])
        for p in fields:
            name = p["name"]
            if name == "geometry":
                plan = row[name]
                if p["type"] == "point":
                    plan = [plan]
                if p["type"] == "polygon":
                    plan = plan["shell"]
                block += pack("<I", len(plan))
                if p.get("datum"):
                    for x, y, z in plan:
                        block += pack("<qqq", x, y, z * 1000 if z is not None else -(1 << 63))
                else:
                    for x, y in plan:
                        block += pack("<qq", x, y)
                continue
            if name not in row:
                block.append(0)
                continue
            value = row[name]
            if value is None:
                block.append(1)
                continue
            block.append(2)
            if p["link"]:
                links = value if isinstance(value, list) else [value]
                block += pack("<I", len(links))
                for link in links:
                    block += string(link)
            elif p["type"] == "str":
                block += string(value)
            else:
                block += pack("<d", value * factors.get(name, 1))
    out.write(pack("<I", len(block)))
    out.write(block)


def generate(path: Path, size: int, seed: int, night: int) -> None:
    """Stream a complete packed snapshot bound to the built schema."""
    if size % 100 or not 100 <= size <= 30_000_000:
        raise ValueError("give a multiple of 100 through thirty million")
    schema = json.loads(Path("target/full/country/schema.json").read_bytes())
    districts = size // 100
    planted = faults(districts, night)
    with path.open("wb") as out:
        out.write(b"LOXROW1\n" + schema["digest"].encode("ascii"))
        for kind in TABLES:
            source = (row for d in range(districts) for row in rows(kind, d, seed, night, planted.get(d, "")))
            table(out, schema, kind, source)
        out.write(pack("<I", 0))
    oracle(path, districts, planted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("size", type=int)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--second", action="store_true")
    args = parser.parse_args()
    generate(args.path, args.size, args.seed, int(args.second))
