"""Measure a full Rust rebuild in the watcher at 8e5b637. Run with .venv/bin/python on Linux."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from .instant import LOX, RULE, checkout, park, verdict
else:
    from instant import LOX, RULE, checkout, park, verdict

# Cargo and its children overlap. Record the start and end of every job,
# and use rustc's own pass timers only on the guest crate.
PROBE = r"""#!/bin/bash
start=$EPOCHREALTIME
job=${0##*/}
case $job in
  cargo) set -- "$REAL_CARGO" "$@" ;;
  runner) job=run ;;
  compiler)
    job=dependency
    if [[ $2 == --crate-name && ( $3 == park || $3 == park_says ) ]]; then
      job=native
      if [[ " $* " == *" --target wasm32-unknown-unknown "* ]]; then
        job=guest
        set -- "$@" -Ztime-passes -Ztime-passes-format=json
      fi
    fi ;;
esac
if [[ $job == guest ]]; then
  "$@" 2>"$COST_LOG/passes"
  status=$?
  grep -v '^time: ' "$COST_LOG/passes" >&2
else
  "$@"
  status=$?
fi
echo "$start $EPOCHREALTIME $job" >> "$COST_LOG/jobs"
exit $status
"""


def clocks(work: Path, env: dict[str, str]) -> None:
    """Keep every probe output outside the watched checkout and Python search paths."""
    tools = work / "tools"
    tools.mkdir()
    for name in ("compiler", "cargo", "runner"):
        path = tools / name
        path.write_text(PROBE)
        path.chmod(0o755)
    probe = work / "probe"
    probe.mkdir()
    shutil.copyfile(Path(__file__).with_name("instant_phases.py"), probe / "sitecustomize.py")
    env.update(
        COST_LOG=str(work),
        REAL_CARGO=shutil.which("cargo") or "cargo",
        SAVE_TIMES=str(work / "clock"),
        PATH=os.pathsep.join([str(tools), env["PATH"]]),
        PYTHONPATH=os.pathsep.join(filter(None, [str(probe), env.get("PYTHONPATH")])),
        RUSTC_WRAPPER=str(tools / "compiler"),
        CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_RUNNER=str(tools / "runner"),
    )


def stages(work: Path, start: int, end: int) -> dict[str, float]:
    """Count concurrent jobs once, giving the rule crate priority over dependencies."""
    events = []
    cargo = []
    for line in (work / "jobs").read_text().splitlines():
        left, right, job = line.split()
        events.extend([(float(left), job, 1), (float(right), job, -1)])
        if job == "cargo":
            cargo.append((float(right) - float(left)) * 1000)
    active: dict[str, int] = defaultdict(int)
    times: dict[str, float] = defaultdict(float)
    previous = 0.0
    for now, job, count in sorted(events):
        for name in ("guest", "native", "run", "dependency", "cargo"):
            if active[name]:
                times[name] += (now - previous) * 1000
                break
        previous = now
        active[job] += count
    marks: dict[str, float] = defaultdict(float)
    for line in (work / "clock").read_text().splitlines():
        name, value = line.split()
        marks[name] += float(value)
    for phase in ("stage", "module", "examples", "load", "tree", "judge"):
        times[phase] = marks[phase]
    times["notice"] = marks["evaluate"] - (marks["ready"] or start / 1e6)
    times["start"] = marks["worker"] - marks["launch"] + ((marks["ready"] - start / 1e6) if marks["ready"] else 0)
    times["write"] = end / 1e6 - marks["output"]
    total = (end - start) / 1e6
    times["other"] = total - sum(times.values())
    times["wall"] = total
    # Three invocations in order at the baseline. Show the cost of their
    # dependencies next to what the declaration and finisher actually do.
    times["cargo_native"], times["cargo_guest"], times["cargo_finish"] = cargo
    for line in (work / "passes").read_text().splitlines():
        if line.startswith("time: "):
            item = json.loads(line[6:])
            if item["pass"] in ("finish_ongoing_codegen", "maybe_perform_lto"):
                times["optimization"] += item["time"] * 1000
    return {key: round(value, 3) for key, value in times.items()}


def run(root: Path, work: Path) -> None:
    """Time the first answer and three edited radii on the 32-row park."""
    env = checkout(root, False)
    clocks(work, env)
    source = RULE.with_suffix(".rs")
    rule = source.read_text()
    (root / "park.json").write_bytes(park(32))
    command: list[str | Path] = [LOX, "watch", source, "--json", "--map", "park.json"]
    start = monotonic_ns()
    with subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE) as proc:
        assert proc.stdout
        try:
            for turn in range(4):
                if turn:
                    for name in ("jobs", "passes", "clock"):
                        (work / name).write_text("")
                    pending = root / "saving"
                    distance = 300 + (0.3 if turn % 2 else 0.01) + turn / 10000
                    pending.write_text(rule.replace("mm(300.0)", f"mm({distance:.4f})"))
                    pending.replace(root / source)
                    start = monotonic_ns()
                line = proc.stdout.readline()
                end = monotonic_ns()
                report = json.loads(line)["judge"]
                assert not report["problems"] and not report["stopped"], report
                keys = {f["key"] for f in report["findings"]}
                assert ("post.clear/P0" in keys) == ("post.clear/P1" in keys) == bool(turn % 2)
                digest = hashlib.sha256(verdict(line)).hexdigest()
                print(json.dumps(dict(turn=turn, sha256=digest, **stages(work, start, end))), flush=True)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(30) == 130


if __name__ == "__main__":
    with TemporaryDirectory() as tree, TemporaryDirectory() as scratch:
        run(Path(tree), Path(scratch))
