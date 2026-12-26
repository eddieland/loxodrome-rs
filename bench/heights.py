"""Compare Python readers and the same short slope on a map full of heights."""

import struct
import sys
from contextlib import closing
from importlib import import_module
from pathlib import Path
from statistics import median
from time import perf_counter

from loxodrome.ext.tables import Table, open_map
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map


def run(fine: bool, old_reader: bool) -> None:
    """Time opening and judging separately. Generate data outside both clocks."""
    pa = import_module("pyarrow")
    park = Use(Path("tests/park"))
    rule = park.rule("chute.steep")
    count = 8192
    key = "heights_um" if fine else "heights_mm"
    scale = 1_000_000 if fine else 1000
    rows = []
    paths = []
    for i in range(count):
        lat = i * 100
        top = 12_345_800 if fine else 12_346
        fall = 140_000 + 200 * (i % 2) if fine else 140 + i % 2
        end = top - fall
        rows.append({"id": str(i), "at": [[lat, 0], [lat, 1797]], key: [top, end]})
        paths.append(struct.pack("<BII6d", 1, 1002, 2, 0, lat / 1e9, top / scale, 1797e-9, lat / 1e9, end / scale))
    table = Table(pa.table({"id": range(count), "geometry": paths}), crs=4326, z="m")
    # The old engine can only take the fine input through geometry.
    sources = ["WKB"] if old_reader else ["rows", "WKB"]
    for source in sources:
        opening, judging = [], []
        for _ in range(14):
            with closing(Judge(park.schema, rule)) as judge:
                start = perf_counter()
                if source == "rows":
                    on = Map.of_rows(park.schema, {"chute": rows})
                else:
                    on = open_map(park.schema, chute=table)
                opened = perf_counter()
                with closing(on):
                    outcome = judge.all()
                    done = perf_counter()
            assert not outcome.gaps
            if old_reader:
                assert not outcome.findings
            else:
                assert len(outcome.findings) == count // 2
                assert {f["measured"] for f in outcome.findings} == {701 if fine else 705}
            opening.append((opened - start) * 1000)
            judging.append((done - opened) * 1000)
        for what, samples in [("open", opening[3:]), ("judge", judging[3:])]:
            middle = median(samples)
            noise = median(abs(x - middle) for x in samples)
            print(f"{source} {key} {what} {middle:.2f} ± {noise:.2f} ms")


if __name__ == "__main__":
    old = "--old-reader" in sys.argv
    run(old or "--fine" in sys.argv, old)
