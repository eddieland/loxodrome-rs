"""Cost of keeping 100,000 comparison keys. Run python -m bench.passes from the root."""

import json
import sys
from contextlib import closing
from pathlib import Path
from statistics import median
from time import process_time_ns

from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map


def main() -> None:
    """Alternate the two settings on one open map. Omit two warmups per setting."""
    park = Path("example/nightly")
    use = Use(park, only=park / "rules/pit_depth.py")
    pits = [{"id": f"P{i:05}", "geometry": [i, 0], "depth": 300} for i in range(100_000)]
    rows = {"crs": "OGC:CRS84", "units": {"pit": {"depth": "mm"}}, "pit": pits}
    expected = ["pit.depth/" + str(p["id"]) for p in pits]
    samples: dict[bool, list[float]] = {False: [], True: []}
    with closing(Map.of_rows(use.schema, rows)) as on, closing(Judge(use.schema, use.rule("pit.depth"))) as rule:
        assert not on.findings
        for i in range(13):
            for record in (False, True) if i % 2 == 0 else (True, False):
                start = process_time_ns()
                out = rule.all(record_passes=record)
                elapsed = (process_time_ns() - start) / 1e6
                assert not (out.gaps or out.findings or out.not_in_data)
                if record:
                    assert out.passed == expected
                    retained = sys.getsizeof(out.passed) + sum(map(sys.getsizeof, out.passed))
                else:
                    assert out.passed is None
                if i >= 2:
                    samples[record].append(elapsed)
                del out
    for record, times in samples.items():
        ms = median(times)
        mad = median(abs(t - ms) for t in times)
        print(f"record_passes={record}: {ms:.1f} ± {mad:.1f} ms CPU")
    print(f"Python list and keys: {retained:,} bytes")
    print(f"Compact JSON list: {len(json.dumps(expected, separators=(',', ':')).encode()):,} bytes")


if __name__ == "__main__":
    main()
