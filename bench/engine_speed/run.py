"""Time whole runs of several builds of lox-judge in turn, and compare every report with that of the first.

    python3 bench/engine_speed/run.py [--runs 7] [--jobs 1,4] NAME=FILE NAME=FILE... -- MAP...

After `bench/full_size/build.py`. Each round starts with another build. It prints, for each map and number of workers,
the median of the whole run, of the part that judges and of the peak of memory, and the gain over the first build.
FILE can be a command, as "node bench/engine_speed/web.mjs ENGINE RULES.mjs" for the page host with one worker.
PARTS=stage,rule adds the stages and the slowest rules.
"""

import json
import os
import shlex
import statistics
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path

USE = Path("target/full/country")
RULES = sorted((USE / "modules").glob("*.wasm"))


def once(program: str, path: str, jobs: str, more: list[str]) -> dict[str, float | str]:
    """One process, from its start to its end."""
    command = [
        *shlex.split(program),
        "--timings",
        "--jobs",
        jobs,
        *more,
        str(USE / "schema.json"),
        path,
        *map(str, RULES),
    ]
    start = time.monotonic()
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # Read on another thread than the one that waits, since either pipe can fill up.
    out, err = process.communicate()
    whole = time.monotonic() - start
    if process.returncode not in (0, 4):
        raise SystemExit(f"{program} {path}: exit {process.returncode}\n{err.decode()[-2000:]}")
    clocks = [json.loads(line) for line in err.decode().splitlines() if line.startswith("{")]
    rules = [one for one in clocks if one["rule"]]
    peak = max(one["peak_kib"] for one in clocks)
    named = {one["stage"]: one["wall_s"] for one in clocks if not one["rule"]}
    return {
        "whole": whole,
        "cpu in rules": sum(one["cpu_s"] for one in rules),
        "peak MiB": peak / 1024,
        "report": sha256(out).hexdigest(),
        **{f"stage {name}": wall for name, wall in named.items()},
        **{f"rule {one['rule']}": one["cpu_s"] for one in rules},
    }


def main() -> None:
    """Interleave the builds and print one line for each."""
    given, maps = sys.argv[1:], []
    if "--" in given:
        at = given.index("--")
        given, maps = given[:at], given[at + 1 :]
    runs, jobs, more, builds = 7, ["1", "4"], [], {}
    while given:
        word = given.pop(0)
        if word == "--runs":
            runs = int(given.pop(0))
        elif word == "--jobs":
            jobs = given.pop(0).split(",")
        elif word == "--record-passes":
            more.append(word)
        else:
            name, file = word.split("=", 1)
            builds[name] = file
    names = list(builds)
    for path in maps:
        for workers in jobs:
            said: dict[str, list[dict[str, float | str]]] = {name: [] for name in names}
            for turn in range(runs):
                for i in range(len(names)):
                    name = names[(i + turn) % len(names)]
                    said[name].append(once(builds[name], path, workers, more))
            reports = {one["report"] for all_ in said.values() for one in all_}
            same = "same reports" if len(reports) == 1 else "REPORTS DIFFER"
            print(f"{Path(path).name}, {workers} worker(s), {runs} runs, {same}")
            for name in names:
                row = f"  {name:12}"
                for key in ("whole", "cpu in rules", "peak MiB"):
                    values = [float(one[key]) for one in said[name]]
                    middle = statistics.median(values)
                    base = statistics.median(float(one[key]) for one in said[names[0]])
                    off = statistics.median(abs(v - middle) for v in values)
                    row += f" | {key} {middle:8.3f} ± {off:.3f} ({middle / base * 100 - 100:+.1f} %)"
                print(row, flush=True)
            for part in filter(None, os.environ.get("PARTS", "").split(",")):
                keys = [key for key in said[names[0]][0] if key.startswith(part)]
                table = {
                    k: [statistics.median(float(one[k]) for one in said[name]) * 1e3 for name in names] for k in keys
                }
                for key, row in sorted(table.items(), key=lambda item: -max(item[1]))[:14]:
                    print(f"    {key:28}" + "".join(f"{ms:9.0f} ms" for ms in row), flush=True)


if __name__ == "__main__":
    main()
