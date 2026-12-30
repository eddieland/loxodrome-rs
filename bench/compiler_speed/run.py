"""Time the installed `lox` from outside: one fresh process per sample, median and spread, with the load beside it.

`python bench/compiler_speed/run.py OUT.json [--rounds 7] [--counts 1,32,100,1000]` from the root of a checkout.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_rules import generate

STAGES = Path(__file__).with_name("stages.py")
MAP = Path("tests/park/three.json")


def once(*args: str, codes: tuple[int, ...] = (0, 4)) -> dict:
    """One command under `stages.py`: the parts, the CPU time with its children, and the largest process."""
    env = {**os.environ, "SPAWNED": str(time.monotonic())}
    process = subprocess.Popen(
        [sys.executable, str(STAGES), *args], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True
    )
    assert process.stderr
    said = process.stderr.read()
    _, status, usage = os.wait4(process.pid, 0)
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode not in codes:
        raise SystemExit(f"{args} gave {process.returncode}\n{said[-3000:]}")
    line = next(line for line in reversed(said.splitlines()) if line.startswith("STAGES "))
    result = json.loads(line.removeprefix("STAGES "))
    result["cpu_ms"] = round(1000 * (usage.ru_utime + usage.ru_stime), 1)
    result["peak_mib"] = round(usage.ru_maxrss / 1024, 1)
    result["load"] = os.getloadavg()[0]
    return result


def middle(samples: list[dict]) -> dict:
    """The median of each number, and the median distance from it."""
    walls = [s["ms"] for s in samples]
    parts = sorted({part for s in samples for part in s["parts"]})
    median = statistics.median(walls)
    return {
        "ms": round(median, 1),
        "mad": round(statistics.median(abs(w - median) for w in walls), 1),
        "low": min(walls),
        "high": max(walls),
        "cpu_ms": statistics.median(s["cpu_ms"] for s in samples),
        "peak_mib": max(s["peak_mib"] for s in samples),
        "load": [round(min(s["load"] for s in samples), 2), round(max(s["load"] for s in samples), 2)],
        "parts": {
            part: [
                round(statistics.median(s["parts"].get(part, [0, 0])[0] for s in samples), 1),
                max(s["parts"].get(part, [0, 0])[1] for s in samples),
            ]
            for part in parts
        },
        "samples": walls,
    }


def main() -> None:
    """Measure each case on folders of its own below target/speed."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--counts", default="1,32,100,1000")
    args = parser.parse_args()
    results = {}
    for count in map(int, args.counts.split(",")):
        folder = Path("target/speed") / f"yard_{count}"
        if folder.exists():
            shutil.rmtree(folder)
        files = generate(folder, count)
        built = Path("target/try") / folder
        rounds = args.rounds if count <= 100 else max(3, args.rounds // 2)
        one = files[len(files) // 2]
        text = one.read_text()
        once("compile", str(folder))
        edits = 0

        def cold(built: Path = built) -> None:
            """As in a fresh checkout: nothing built, and no memory of the type checker."""
            shutil.rmtree(built, ignore_errors=True)
            shutil.rmtree(".mypy_cache", ignore_errors=True)

        def edit(one: Path = one, text: str = text) -> None:
            """One more trailing comment in the body: other bytes, the same answers."""
            nonlocal edits
            edits += 1
            one.write_text(text.replace("EXAMPLES = [", f"EDIT = {edits}\n\nEXAMPLES = [", 1))

        def nothing() -> None:
            pass

        cases = {
            "compile, cold": (cold, ("compile", str(folder))),
            "compile, one edited": (edit, ("compile", str(folder))),
            "compile, nothing changed": (nothing, ("compile", str(folder))),
            "check, nothing changed": (nothing, ("check", str(folder))),
            "judge, one edited": (edit, ("judge", str(folder), "--map", str(MAP), "--json")),
            "judge, nothing changed": (nothing, ("judge", str(folder), "--map", str(MAP), "--json")),
        }
        if count == 1:
            cases["one file: compile, edited"] = (edit, ("compile", str(one)))
            cases["one file: try, edited"] = (edit, ("try", str(one), "--map", str(MAP)))
        for name, (before, command) in cases.items():
            samples = []
            for turn in range(rounds + 1):
                before()
                sample = once(*command)
                if turn:  # The first one warms the file cache.
                    samples.append(sample)
            results[f"{count}: {name}"] = found = middle(samples)
            print(f"{count:5} {name:28} {found['ms']:9.1f} ± {found['mad']:6.1f} ms, load {found['load']}", flush=True)
            args.out.write_text(json.dumps(results, indent=1))
        one.write_text(text)


if __name__ == "__main__":
    main()
