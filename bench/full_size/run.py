"""Time one lox-judge process on Linux, preserving its report and named clocks."""

import argparse
import hashlib
import json
import resource
import subprocess
import time
from pathlib import Path

USE = Path("target/full/country")


def check(report: Path, expected: Path) -> None:
    """Require every key once, no surprises and precisely the unknown cells."""
    planted = json.loads(expected.read_text())
    result = json.loads(report.read_bytes())
    assert len(result["builds"]) == 60 and not result.get("missing_tables")
    assert not result["problems"]
    for part in (result, result["tried"]):
        assert not part["stopped"], part["stopped"]
        assert not part["not_in_data"]
    keys = [f["key"] for f in result["findings"] + result["tried"]["findings"]]
    assert sorted(keys) == planted["keys"], (len(keys), keys[:20], planted)
    assert not result["tried"]["gaps"]
    gaps = result["gaps"]
    assert len(gaps) == planted["missing"], (len(gaps), gaps[:4])
    previous = ""
    for gap in gaps:
        key = gap["key"]
        assert key > previous and key.startswith("sign.letter/S") and gap["reason"] == "missing_value", gap
        d, i = int(key[-8:-2]), int(key[-2:])
        assert d < len(gaps) // 3 and i < 30 and (i + d) % 10 == 0
        previous = key


def run(path: Path, out: Path, command: list[str], cap: int) -> None:
    """A guard stops only this process before the kernel has to choose one."""
    modules = sorted((USE / "modules").glob("*.wasm"))
    assert len(modules) == 60
    args: list[str | Path] = [*command, "--timings", USE / "schema.json", path, *modules]
    report, log = Path(f"{out}.report"), Path(f"{out}.jsonl")
    stopped = False
    with report.open("wb") as sink, log.open("wb") as clocks:
        start = time.monotonic()
        with subprocess.Popen(args, stdout=sink, stderr=clocks) as process:
            while process.poll() is None:
                try:
                    process.wait(0.05)
                except subprocess.TimeoutExpired:
                    try:
                        status = Path(f"/proc/{process.pid}/status").read_text()
                    except FileNotFoundError:
                        continue
                    if any(
                        line.startswith("VmRSS:") and int(line.split()[1]) > cap * 1024 for line in status.splitlines()
                    ):
                        process.kill()
                        stopped = True
        elapsed = time.monotonic() - start
        used = resource.getrusage(resource.RUSAGE_CHILDREN)
    summary = dict(
        stage="total",
        wall_s=elapsed,
        cpu_s=used.ru_utime + used.ru_stime,
        peak_kib=used.ru_maxrss,
        code=process.returncode,
        guard_mib=cap if stopped else None,
        sha256=hashlib.sha256(report.read_bytes()).hexdigest() if not stopped else None,
    )
    print(out, summary, flush=True)
    with log.open("a") as clocks:
        print(json.dumps(summary), file=clocks)
    if stopped:
        raise SystemExit("stopped at RSS guard")
    if process.returncode != 4:
        raise SystemExit(f"judge exited {process.returncode}, see {report} and {log}")
    check(report, path.with_suffix(".expected"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cap-mib", type=int, default=12288)
    parser.add_argument("map", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    given = parser.parse_args()
    run(given.map, given.out, given.command or ["target/release/lox-judge"], given.cap_mib)
