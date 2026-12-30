"""Judge folders of compiled rules with `lox-judge` in the ways of host/src/ready.rs, and compare every report.

`python bench/compiler_speed/host.py MAP.json FOLDER… [--rounds 7]`, where a folder has schema.json and the modules.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import time
from pathlib import Path

JUDGE = "target/release/lox-judge"
MEASURES = "tests/park/measures/park-measures.wasm"
KEPT = Path("target/speed/kept")
WAYS = {
    "today": {"LOX_COMPILE_JOBS": "1"},
    "threads": {},
    "keep the code, first run": {"LOX_COMPILED": str(KEPT)},
    "keep the code, later runs": {"LOX_COMPILED": str(KEPT)},
}


def main() -> None:
    """Take turns, so that a busy moment hits every way."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map")
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--rounds", type=int, default=7)
    args = parser.parse_args()
    for folder in args.folders:
        modules = sorted(map(str, folder.glob("*.wasm")))
        command = [JUDGE, "--timings", "--record-passes", "--", str(folder / "schema.json"), args.map, *modules]
        seen: dict[str, list[tuple[float, float, float]]] = {way: [] for way in WAYS}
        reports = set()
        for _ in range(args.rounds + 1):
            for way, extra in WAYS.items():
                if "first" in way:
                    shutil.rmtree(KEPT, ignore_errors=True)
                before = os.times()
                start = time.monotonic()
                done = subprocess.run([*command, MEASURES], env={**os.environ, **extra}, capture_output=True, text=True)
                wall = time.monotonic() - start
                after = os.times()
                stages = [json.loads(line) for line in done.stderr.splitlines() if line.startswith('{"stage"')]
                setup = next((one["wall_s"] for one in stages if one["stage"] == "setup"), 0)
                cpu = after.children_user + after.children_system - before.children_user - before.children_system
                seen[way].append((wall * 1000, setup * 1000, cpu * 1000))
                reports.add((done.returncode, done.stdout))
        same = "all reports are the same bytes" if len(reports) == 1 else f"{len(reports)} DIFFERENT REPORTS"
        size = sum(file.stat().st_size for file in KEPT.iterdir())
        print(f"{folder}: {len(modules)} rules, {same}, {size / 2**20:.1f} MiB kept, load {os.getloadavg()[0]:.2f}")
        for way, rounds in seen.items():
            wall, setup, cpu = ([one[at] for one in rounds[1:]] for at in range(3))
            middle = statistics.median(wall)
            off = statistics.median(abs(one - middle) for one in wall)
            print(
                f"  {way:26} {middle:8.1f} ± {off:5.1f} ms, before the map {statistics.median(setup):8.1f}, "
                f"processor {statistics.median(cpu):8.1f}, fastest {min(wall):8.1f}"
            )


if __name__ == "__main__":
    main()
