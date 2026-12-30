"""After guests.sh: judge the maps with the Rust modules of both ways, and compare all but the digests of the modules.

`python bench/compiler_speed/guests.py MAP.json…` from the root.
"""

import json
import statistics
import subprocess
import sys
from pathlib import Path

WORK = Path("target/speed/guests")


def judged(way: str, rows: str) -> dict:
    """The report, with the passes and the calls of each rule."""
    modules = sorted(map(str, (WORK / way).glob("*.wasm")))
    command = ["target/release/lox-judge", "--record-passes", "--grants", "100", "--budgets", "tests/park/budgets.toml", "--"]
    done = subprocess.run(
        [*command, str(WORK / "schema.json"), rows, *modules, "tests/park/measures/park-measures.wasm"],
        capture_output=True,
        text=True,
    )
    said = json.loads(done.stdout)
    for build in said["builds"].values():
        build.pop("module")
    said["exit"] = done.returncode
    # The report names the file that a stopped rule came from.
    return json.loads(json.dumps(said).replace(f"{WORK}/{way}/", ""))


different = 0
for rows in sys.argv[1:]:
    before, after = (judged(way, rows) for way in ("before", "after"))
    different += before != after
    counts = {part: len(before.get(part) or []) for part in ("builds", "findings", "gaps", "passed", "stopped")}
    print("same     " if before == after else "DIFFERENT", rows, counts)
    if before != after:
        for part in before:
            if before[part] != after.get(part):
                print("   ", part, json.dumps(before[part])[:600], "\n   ", json.dumps(after.get(part))[:600])
for way in ("before", "after"):
    times = [int(line.split()[1]) for line in (WORK / "times").read_text().splitlines() if line.startswith(way + " ")]
    size = sum(file.stat().st_size for file in (WORK / way).glob("*.wasm"))
    print(way, len(times), "builds, median", statistics.median(times[1:]), "ms, together", size, "bytes")
sys.exit(different > 0)
