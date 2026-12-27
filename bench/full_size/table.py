"""Render the per-rule appendix from fresh-process JSON lines."""

import json
import sys
from pathlib import Path


def column(path: Path) -> dict[str, str]:
    """Read a successful run. Show time including waits and peak RSS up through each sample."""
    entries = [json.loads(line) for line in path.read_text().splitlines()]
    total = entries[-1]
    assert total["stage"] == "total" and total["code"] == 4
    result = {}
    for entry in entries:
        name = entry["rule"] if entry["stage"] == "rule" else entry["stage"]
        wall = entry["wall_s"]
        cpu = entry["cpu_s"]
        peak = entry["peak_kib"] / 1024
        result[name] = f"{wall * 1000:.1f} / {cpu * 1000:.1f} / {peak:.0f} / {wall / total['wall_s']:.1%}"
    return result


if __name__ == "__main__":
    runs = [column(Path(path)) for path in sys.argv[1:]]
    print("| Stage or rule | " + " | ".join(Path(path).stem for path in sys.argv[1:]) + " |")
    print("| --- |" + " ---: |" * len(runs))
    for name in runs[0]:
        print(f"| `{name}` | " + " | ".join(run[name] for run in runs) + " |")
