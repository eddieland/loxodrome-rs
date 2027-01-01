"""Time one map per process. Run at the repository root with python -m bench.tables rows 1000 2."""

import resource
import sys
from importlib import import_module
from pathlib import Path
from time import perf_counter
from typing import Any

from loxodrome.rules import Schema, core
from loxodrome.rules.load import schema_at
from loxodrome.rules.run import Map


def rows(count: int, size: int) -> dict[str, Any]:
    """A family of eastbound beams. Supply the rows, as a caller would."""
    return {
        "crs": "OGC:CRS84",
        "swing": [
            {
                "id": str(i),
                "seats": 2,
                "geometry": [[20_000_000_000 + j * 5000, 10_000_000_000 + i] for j in range(size)],
            }
            for i in range(count)
        ],
    }


def arrow(count: int, size: int, name: str = "swing") -> Any:
    """Native GeoArrow points for posts and lines for slides or swings."""
    import numpy as np

    pa = import_module("pyarrow")

    lat = np.repeat((np.arange(count) + 10_000_000_000) / 1e9, size)
    lon = np.tile((np.arange(size) * 5000 + 20_000_000_000) / 1e9, count)
    positions = pa.StructArray.from_arrays([lon, lat], fields=[pa.field(k, pa.float64(), nullable=False) for k in "xy"])
    if name == "post":
        if size != 1:
            raise ValueError("A post needs one vertex.")
        geometry, encoding = positions, "point"
    else:
        geometry = pa.ListArray.from_arrays(
            np.arange(count + 1, dtype="int32") * size,
            positions,
            type=pa.list_(pa.field("vertices", positions.type, nullable=False)),
        )
        encoding = "linestring"
    data = pa.table({"id": np.arange(count)})
    if name == "swing":
        data = data.append_column("seats", pa.array(np.full(count, 2)))
    field = pa.field(
        "geometry",
        geometry.type,
        metadata={"ARROW:extension:name": f"geoarrow.{encoding}", "ARROW:extension:metadata": '{"crs":"OGC:CRS84"}'},
    )
    return data.append_column(field, geometry)


def via_rows(schema: Schema, data: Any) -> Map:
    """What if we passed the same checked coordinates and seats to Map.of_rows?"""
    from loxodrome.ext.tables import Table, _read

    batch = _read(schema, schema.kinds[0], Table(data), {}, None)
    positions = batch.positions
    assert positions is not None
    [(_, seats)] = batch.numbers
    supplied = []
    for i, key in enumerate(batch.ids):
        first, last = positions.starts[i : i + 2]
        at = list(zip(positions.lon[first:last].tolist(), positions.lat[first:last].tolist()))
        supplied.append({"id": key, "seats": seats[i], "geometry": at})
    return Map.of_rows(schema, {"crs": "OGC:CRS84", "swing": supplied})


def direct(schema: Schema, name: str, data: Any) -> Map:
    """Use the strict table reader with a single kind."""
    from loxodrome.ext.tables import open_map

    return open_map(schema, **{name: data})


def main(method: str, count: int, size: int) -> None:
    """Time input through a connected map, excluding generation and verification."""
    name = {"post": "post", "batches": "post", "slide": "slide"}.get(method, "swing")
    schema = schema_at(Path("example/playground" if name == "swing" else "tests/park"))
    kind = next(i for i, k in enumerate(schema.kinds) if k.table == name)
    if method == "rows":
        data = rows(count, size)
        Map.of_rows(schema, rows(1, size)).close()
    else:
        data = arrow(count, size, name)
        if method == "batches":
            # As a stream that sends each post in a record batch of its own.
            data = type(data).from_batches(data.to_batches(max_chunksize=1))
        direct(schema, name, data.slice(0, 1)).close()
    start = perf_counter()
    if method == "rows":
        m = Map.of_rows(schema, data)
    elif method == "via":
        m = via_rows(schema, data)
    elif method in ("direct", "post", "batches", "slide"):
        m = direct(schema, name, data)
    else:
        raise ValueError("choose rows, via, direct, post, batches or slide")
    elapsed = perf_counter() - start
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    assert not m.findings and len(core.things(kind)) == count
    for i in (0, count // 2, count - 1):
        assert core.id_of(i) == str(i) and core.position_count(i) == size
        if name == "swing":
            assert core.number_of(i, schema.property(schema.kinds[kind], "seats").number) == 2
        p = core.place_on(i, -1)
        assert (
            core.place_lat_ndeg(p) == 10_000_000_000 + i
            and core.place_lon_ndeg(p) == 20_000_000_000 + (size - 1) * 5000
        )
    m.close()
    print(f"{method} {count} {size} {elapsed:.4f} s {peak:.0f} MiB")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
