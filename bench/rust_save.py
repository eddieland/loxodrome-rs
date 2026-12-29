"""Time two changed Rust judges, optionally retaining the compiler trace for each save on Linux."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING or __package__:
    from .instant import LOX, PARK, checkout, park
else:
    from instant import LOX, PARK, checkout, park

# Cargo, its two native programs, and all rustc jobs share a clock. Save
# compiler passes separately so Cargo cannot replay them on a fresh hit.
WRAPPER = r"""#!/bin/bash
start=$EPOCHREALTIME
name=${0##*/}
case $name in
 cargo)
   name=cargo-$1
   set -- "$REAL_CARGO" "$@" ;;
 runner) name=${1##*/} ;;
 compiler)
   name=probe
   if [[ $2 == --crate-name ]]; then
     name=$3
     case "$name" in
       park|park_says)
         if [[ " $* " == *" --target wasm32-unknown-unknown "* ]]; then
           name=guest
           echo "$@" > "$LOX_TRACE/guest.args"
           if [[ $LOX_LLVM == 1 ]]; then
             for arg in "$@"; do
               if [[ $previous == --out-dir ]]; then timeline=$arg/park.llvm_timings.json; fi
               previous=$arg
             done
             set -- "$@" -Zllvm-time-trace
           fi
         fi
         set -- "$@" -Ztime-passes -Ztime-passes-format=json ;;
     esac
   fi ;;
esac
case "$name" in
 park|park_says|guest)
    "$@" 2>"$LOX_TRACE/$name.log"
    status=$?
    grep -v '^time: ' "$LOX_TRACE/$name.log" >&2 ;;
 *) "$@"; status=$? ;;
esac
echo "$start $EPOCHREALTIME $$ $name" >> "$LOX_TRACE/jobs"
if [[ $status == 0 && -n $timeline ]]; then cp "$timeline" "$LOX_TRACE/llvm.json" || exit 1; fi
exit $status
"""


def instrument(root: Path, env: dict[str, str]) -> None:
    """Add clocks only inside the temporary checkout."""
    trace = root / "trace"
    trace.mkdir()
    for tool in ("cargo", "compiler", "runner"):
        path = trace / tool
        path.write_text(WRAPPER)
        path.chmod(0o755)
    probe = root / "probe"
    probe.mkdir()
    shutil.copyfile(Path(__file__).with_name("instant_phases.py"), probe / "sitecustomize.py")
    env.update(
        PYTHONPATH=os.pathsep.join([str(probe), *filter(None, [env.get("PYTHONPATH")])]),
        SAVE_TIMES=str(trace / "clock"),
        LOX_TRACE=str(trace),
        REAL_CARGO=shutil.which("cargo") or "cargo",
        PATH=f"{trace}:{env['PATH']}",
        RUSTC_WRAPPER=str(trace / "compiler"),
        CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_RUNNER=str(trace / "runner"),
    )


def spans(jobs: list[tuple[float, float, int, str]]) -> float:
    """Milliseconds with any of these jobs active. Count parallel work once."""
    end = total = 0.0
    for left, right, _, _ in sorted(jobs):
        total += max(0.0, right - max(end, left))
        end = max(right, end)
    return total * 1000


def summarize(trace: Path, output: Path) -> dict[str, float]:
    """Keep the timeline and actual pass logs. Only count disjoint rustc passes."""
    jobs = []
    for line in (trace / "jobs").read_text().splitlines():
        start, end, pid, name = line.split()
        jobs.append((float(start), float(end), int(pid), name))
    first = min(left for left, *_ in jobs)
    events = [
        dict(ph="X", pid=1, tid=pid, name=name, ts=round((left - first) * 1e6), dur=round((right - left) * 1e6))
        for left, right, pid, name in sorted(jobs)
    ]
    (trace / "trace.json").write_text(json.dumps(dict(traceEvents=events)))
    cargo = [job for job in jobs if job[-1].startswith("cargo-")]
    children = [job for job in jobs if job not in cargo]
    programs = ("park-says", "lox-schema")
    rules = ("park", "park_says", "guest")
    times: dict[str, float] = defaultdict(float)
    times["cargo"] = spans(cargo) - spans(children)
    times["deps"] = spans([job for job in children if job[-1] not in (*rules, *programs, "probe")])
    times["programs"] = spans([job for job in children if job[-1] in programs])
    for name in rules:
        side = "wasm" if name == "guest" else "native"
        times[side] += spans([job for job in children if job[-1] == name])
        for line in (trace / f"{name}.log").read_text().splitlines():
            if line.startswith("time: "):
                data = json.loads(line[6:])
                part = data["pass"]
                if part in ("macro_expand_crate", "resolve_crate", "type_check_crate", "MIR_checking"):
                    times[f"{side}_check"] += data["time"] * 1000
                if part in ("codegen_crate", "finish_ongoing_codegen", "maybe_perform_lto", "run_linker"):
                    times[f"{side}_{part}"] += data["time"] * 1000
    for line in (trace / "clock").read_text().splitlines():
        key, value = line.split()
        if key in ("module", "examples", "judge", "rust", "finish"):
            times[key] += float(value)
    output.mkdir(parents=True, exist_ok=False)
    for path in trace.iterdir():
        if not os.access(path, os.X_OK):
            shutil.move(path, output / path.name)
    return {name: round(ms, 2) for name, ms in times.items()}


def change(name: str, rule: str, turn: int) -> str:
    """Switch which side of a real boundary the first post lies on."""
    if name == "post_clear":
        radius = 300 + (0.30 if turn % 2 else 0.01) + turn / 10000
        return rule.replace("mm(300.0)", f"mm({radius:.4f})")
    sign = "-" if turn % 2 else "+"
    return rule.replace("distance_to(post.place())", f"distance_to(post.place()) {sign} mm({0.06 + turn / 100000:.5f})")


def run(root: Path, name: str, turns: int, trace: Path | None, trial: str) -> None:
    """Measure through the full reply, retaining the first source save."""
    env = checkout(root, False)
    if trace:
        instrument(root, env)
    if trial == "serial":
        with (root / "Makefile").open("a") as make:
            print("\n.NOTPARALLEL:", file=make)
    elif trial == "restart":
        # Include interpreter startup and a new private copy on every save.
        probe = root / "restart"
        probe.mkdir()
        (probe / "sitecustomize.py").write_text("""
import sys
if sys.argv[0] != "-m":
    from loxodrome.rules.watch_build import Compiler
    build = Compiler.build
    def restart(self, *args, **kwargs):
        self.close()
        return build(self, *args, **kwargs)
    Compiler.build = restart
""")
        env["PYTHONPATH"] = os.pathsep.join([str(probe), *filter(None, [env.get("PYTHONPATH")])])
    rule = PARK / f"rules/{name}.rs"
    original = rule.read_text()
    data = json.loads(park(32))
    if name == "post_tether":
        # From the start of S0 to P0 is 1,500.03 mm. The rule compares before rounding.
        data["slide"][0].update(geometry=[[13475, 0], [13475, 9000]], posts=["P0"])
    (root / "map.json").write_text(json.dumps(data))
    start = monotonic_ns()
    proc = subprocess.Popen(
        [LOX, "watch", rule, "--json", "--map", "map.json"], cwd=root, env=env, stdout=subprocess.PIPE
    )
    try:
        assert proc.stdout
        for i in range(turns + 1):
            if i:
                pending = root / "saving"
                pending.write_text(change(name, original, i))
                pending.replace(root / rule)
                start = monotonic_ns()
            line = proc.stdout.readline()
            wall = (monotonic_ns() - start) / 1e6
            answer = json.loads(line)
            report = answer.get("judge")
            assert report and not report["problems"] and not report["stopped"], line[:2000]
            key = "post.tether/S0/P0" if name == "post_tether" else "post.clear/P0"
            keys = {f["key"] for f in report["findings"]}
            assert (key in keys) == (bool(i % 2) == (name == "post_clear")), keys
            stats: dict[str, Any] = dict(
                rule=name, turn=i, wall=round(wall, 2), trial=trial, preview=answer["build"].get("preview", False)
            )
            if trace:
                stats.update(summarize(root / "trace", trace / name / str(i)))
            print(json.dumps(stats), flush=True)
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(30) == 130


def main() -> None:
    """Copy the full park once per cold start. See bench/rust-save.md."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--turns", type=int, choices=range(1, 1001), default=5, metavar="N")
    clocks = parser.add_mutually_exclusive_group()
    clocks.add_argument("--trace", type=Path)
    clocks.add_argument("--trial", choices=("restart", "serial"), default="live")
    parser.add_argument("--rule", choices=("post_tether", "post_clear"))
    args = parser.parse_args()
    for name in [args.rule] if args.rule else ["post_tether", "post_clear"]:
        with TemporaryDirectory() as tmp:
            run(Path(tmp), name, args.turns, args.trace, args.trial)


if __name__ == "__main__":
    main()
