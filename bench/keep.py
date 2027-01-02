"""Compare map encodings on the same already converted rows. Run python -m bench.keep."""

import gc
import json
import struct
import sys
import tempfile
import zlib
from contextlib import closing
from importlib import import_module
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import perf_counter
from typing import Any

pa = import_module("pyarrow")
Row = dict[str, Any]


def park(n: int) -> Row:
    """An invented survey. Heights here are already whole micrometres."""
    header = {
        "covers": {
            "shell": [[-200000, -200000], [200000, -200000], [200000, 200000], [-200000, 200000]],
            "kinds": {"slide": "world"},
            "incoming_m": {"frame.posts": 3},
        },
        "rejected": [
            {
                "id": "S:05",
                "source": [2, False],
                "kind": "slide",
                "plan": [],
                "links": {"posts": ["P:2", "P:2"]},
                "finding": {"key": "schema.geometry/S:05@geometry", "row": 1, "found": []},
            }
        ],
    }
    chutes = []
    for i in range(n):
        x, y = 120_000_000_000 + i % 1000 * 7001, 4_000_000_000 + i // 1000 * 9001
        row = {
            "id": "C:" + (str(10**25 + i) if i == 0 else str(i)),
            "integer": i % 2 == 0,
            "prefix_bytes": 2,
            "geometry": [[x, y, 1800000 + i], [x + 21345, y, None if i % 7 else 0]],
        }
        if i % 3:
            row["corner"] = None if i % 3 == 1 else "A"
        chutes.append(row)
    return {"header": header, "chute": chutes, "slide": []}


def compact(data: Any) -> bytes:
    """JSON without whitespace."""
    return json.dumps(data, separators=(",", ":")).encode()


def write_arrow(folder: Path, data: Row) -> None:
    """IPC file per supplied kind, explicit presence for nullable columns."""
    (folder / "header").write_bytes(compact(data["header"]))
    fields = [
        ("id", pa.string()),
        ("integer", pa.bool_()),
        ("prefix_bytes", pa.uint8()),
        ("geometry", pa.list_(pa.list_(pa.int64(), 3))),
        ("corner", pa.string()),
        ("known", pa.bool_()),
    ]
    options = pa.ipc.IpcWriteOptions(compression="zstd")
    for name in ("chute", "slide"):
        schema = pa.schema(fields if name == "chute" else [fields[0]])
        with pa.ipc.new_file(str(folder / name), schema, options=options) as writer:
            for start in range(0, len(data[name]), 65536):
                batch = [dict(r, known="corner" in r) for r in data[name][start : start + 65536]]
                writer.write_table(pa.Table.from_pylist(batch, schema=schema))


def read_arrow(folder: Path) -> Row:
    """Return the same materialized rows as the JSON reader."""
    data = {"header": json.loads((folder / "header").read_bytes())}
    for name in ("chute", "slide"):
        table = pa.ipc.open_file(str(folder / name)).read_all()
        data[name] = rows = table.to_pylist()
        for row in rows:
            if not row.pop("known"):
                del row["corner"]
    return data


def main(n: int, method: str) -> None:
    """Time the codec and file access only. Check every row after stopping the clock."""
    data = park(n)
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as warm:
        folder = Path(tmp)
        write_arrow(Path(warm), park(1))
        read_arrow(Path(warm))
        gc.collect()
        start = perf_counter()
        if method == "arrow":
            write_arrow(folder, data)
        else:
            (folder / "rows").write_bytes(zlib.compress(compact(data), 6))
        written = perf_counter()
        opened = (
            read_arrow(folder) if method == "arrow" else json.loads(zlib.decompress((folder / "rows").read_bytes()))
        )
        end = perf_counter()
        assert opened == data
        size = sum(p.stat().st_size for p in folder.iterdir())
        print(method, n, size, f"{written - start:.4f}", f"{end - written:.4f}", flush=True)


def whole(n: int) -> None:
    """Exercise the finished writer on a loaded WKB table, including the judgement and all passing keys."""
    from loxodrome.ext.tables import Table, open_map
    from loxodrome.rules.keep import replay
    from loxodrome.rules.load import Use
    from loxodrome.rules.run import Judge

    folder = Path("tests/park")
    rules = Use(folder, only=folder / "rules/chute_steep.py")

    def chute(i: int) -> bytes:
        x, y = 120 + (i % 1000) * 0.000007001, 4 + (i // 1000) * 0.000009001
        z_mm = i % 1000
        return struct.pack("<BII6d", 1, 1002, 2, x, y, (1800 + z_mm) / 1000, x + 0.000021345, y, (1700 + z_mm) / 1000)

    data = pa.table(
        {"id": pa.array(range(n), type=pa.int64()), "geometry": pa.array(map(chute, range(n)), pa.binary())}
    )
    chutes = Table(data, crs="OGC:CRS84", prefix="C:", z="m")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "park.lox"
        with (
            closing(open_map(rules.schema, chute=chutes)) as on,
            closing(Judge(on.schema, rules.rule("chute.steep"))) as judge,
        ):
            gc.collect()
            start = perf_counter()
            original = on.keep(path, [judge], record_passes=True)
            written = perf_counter()
        assert not original["stopped"] and len(original["passed"]) == n
        del data, chutes
        gc.collect()
        closed = perf_counter()
        fresh = replay(path)
        opened = perf_counter()
        assert original == fresh
        print(
            "whole",
            n,
            path.stat().st_size,
            f"{written - start:.3f}",
            f"{opened - closed:.3f}",
            getrusage(RUSAGE_SELF).ru_maxrss,
        )


if __name__ == "__main__":
    if sys.argv[2] == "whole":
        whole(int(sys.argv[1]))
    else:
        main(int(sys.argv[1]), sys.argv[2])
