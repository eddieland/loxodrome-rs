"""Time the park on Linux. Run make measures, then uv run python -m bench.incremental 100000."""

import json
import sys
from contextlib import closing
from pathlib import Path
from random import Random
from resource import RUSAGE_SELF, getrusage
from time import perf_counter
from typing import Any
from unittest.mock import patch

from loxodrome.rules import core
from loxodrome.rules.load import Use
from loxodrome.rules.measurement import Asked
from loxodrome.rules.run import Judge, Live, Map, Rows

CRS = "OGC:CRS84"
RULES = ("post.clear", "post.near", "post.strip")


def post(i: int, move: bool = False) -> dict[str, Any]:
    """Move an even post to within 300 mm of the next post."""
    x = (i % 1000) * 30_000 + (28_000 if move else 0)
    return {"id": f"P{i}", "geometry": [x, (i // 1000) * 30_000], "age_group": None}


def snapshot(n: int) -> str:
    """Two short slides on every hundredth post. Keep just the JSON for opening."""
    slides = []
    for i in range(0, n, 100):
        x, y = post(i)["geometry"]
        for side in (-1, 1):
            slides.append(
                {
                    "id": f"S{i}/{side}",
                    "geometry": [[x + side * 1000, y], [x + side * 1000, y + 5000]],
                    "posts": [f"P{i}"],
                    "age_group": None,
                }
            )
    header = json.dumps({"crs": CRS, "net": [], "slide": slides})
    return header[:-1] + ',"post":[' + ",".join(json.dumps(post(i)) for i in range(n)) + "]}"


def memory() -> dict[str, float]:
    """Process resident and high-water marks in MiB, including the allocator."""
    rss = next(line for line in Path("/proc/self/status").read_text().splitlines() if line.startswith("VmRSS:"))
    return {"rss": int(rss.split()[1]) / 1024, "peak": getrusage(RUSAGE_SELF).ru_maxrss / 1024}


def log(stage: str, **data: float) -> None:
    """Milliseconds and MiB, one sample per line."""
    print(json.dumps({"stage": stage, **data, **memory()}), flush=True)


def run(n: int, repeats: int) -> None:
    """Time row replacement, a first search, module starts, the remaining work and the report."""
    park = Use(Path("tests/park"))
    rules = [park.rule(name) for name in RULES]
    data = snapshot(n)
    log("input", posts=n)
    start = perf_counter()
    on = Map.of_rows(park.schema, data)
    log("open", ms=1000 * (perf_counter() - start))
    del data
    log("map")
    with closing(on), closing(Judge(park.schema, rules[0])) as probe:
        start = perf_counter()
        core.judge_near(probe.number, 0)
        log("tree", ms=1000 * (perf_counter() - start))
        start = perf_counter()
        with closing(Judge(park.schema, rules[2])) as strip:
            log("load_strip", ms=1000 * (perf_counter() - start))
            start = perf_counter()
            with strip.asked.here():
                log("start_strip", ms=1000 * (perf_counter() - start))
        times: dict[str, float] = {}
        change, launch = Map.change, Asked._start

        def edit(on: Map, rows: Rows) -> tuple[set[int], set[int]]:
            before = perf_counter()
            changed, came = change(on, rows)
            middle = perf_counter()
            # One extra query isolates the lazy build from the rest of Live.change.
            core.judge_near(probe.number, next(iter(changed)))
            times["tree"] = 1000 * (perf_counter() - middle)
            times["rows"] = 1000 * (middle - before)
            return changed, came

        def modules(asked: Asked) -> None:
            if not asked._names:
                return launch(asked)
            before = perf_counter()
            launch(asked)
            times["start"] = times.get("start", 0) + 1000 * (perf_counter() - before)

        with patch.object(Map, "change", edit), patch.object(Asked, "_start", modules):
            start = perf_counter()
            for rule in rules:
                with closing(Judge(park.schema, rule)) as judge:
                    result = judge.all()
                    assert not result.findings and not result.gaps and not result.missing_tables
            log("all", ms=1000 * (perf_counter() - start), **times)
            times.clear()
            start = perf_counter()
            live = Live(on, rules)
            log("live", ms=1000 * (perf_counter() - start), jobs=len(live.said), **times)
            try:
                ids = [0, *Random(42).sample(range(2, n, 2), 9999)]
                for count in (1, 100, 10_000):
                    for _ in range(repeats):
                        rows = {"crs": CRS, "post": [post(i, True) for i in ids[:count]]}
                        times.clear()
                        start = perf_counter()
                        old = live.change(rows)
                        middle = perf_counter()
                        change_memory = memory()
                        reporting = perf_counter()
                        report = live.outcome()
                        end = perf_counter()
                        assert not report.gaps and not report.missing_tables
                        different = sum(vars(before) != vars(live.said[key]) for key, before in old.items())
                        log(
                            "change",
                            count=count,
                            ms=1000 * (middle - start),
                            report=1000 * (end - reporting),
                            before_report=change_memory["rss"],
                            jobs=len(old),
                            different=different,
                            findings=len(report.findings),
                            **times,
                        )
                        del old, report
                        live.change({"crs": CRS, "post": [post(i) for i in ids[:count]]})
            finally:
                for judge in live.judges:
                    judge.close()


if __name__ == "__main__":
    run(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 5)
