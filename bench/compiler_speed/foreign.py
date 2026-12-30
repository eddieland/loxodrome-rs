"""Time one saved rule in TypeScript or Rust through `lox try --make`, and each program that the Makefile starts.

`python bench/compiler_speed/foreign.py RULE [--rounds 5] [--command try]` from the root. The rule gets a new
comment for each round and its old text at the end. Shims for cargo, node and rustc in front of PATH write down the clock.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

SHIM = """#!/usr/bin/env python3
import json, os, subprocess, sys, time
start = time.monotonic()
status = subprocess.run([{real!r}, *sys.argv[1:]]).returncode
with open({log!r}, "a") as out:
    out.write(json.dumps([{name!r}, sys.argv[1:], start, time.monotonic()]) + "\\n")
sys.exit(status)
"""


def step(name: str, args: list[str]) -> str:
    """What a program was started for."""
    words = " ".join(args)
    if name == "node":
        return "node: check, declare and read the rule (build.mjs)"
    if "wasm32" in words:
        return "cargo build of the Wasm module" + (" of measurements" if "measures" in words else "")
    if "clippy" in words:
        return "cargo clippy"
    if "-says" in words:
        return "cargo run of the declaration"
    if "loxodrome-compiler" in words:
        return "cargo run lox-compile"
    if "loxodrome-schema" in words:
        return "cargo run lox-schema " + args[args.index("--") + 1]
    return f"{name} {words[:40]}"


def main() -> None:
    """Print medians in ms."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rule", type=Path)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--command", default="try")
    parser.add_argument("--unchanged", action="store_true", help="do not edit the rule between the rounds")
    args = parser.parse_args()
    text = args.rule.read_text()
    rounds = []
    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder) / "log"
        for name in ("cargo", "node"):
            shim = Path(folder) / name
            shim.write_text(SHIM.format(real=shutil.which(name), log=str(log), name=name))
            shim.chmod(0o755)
        env = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"}
        command = [str(Path(sys.executable).with_name("lox")), args.command, "--make", str(args.rule)]
        if args.command == "try":
            command += ["--map", "tests/park/three.json"]
        try:
            for turn in range(args.rounds + 1):
                if not args.unchanged:
                    args.rule.write_text(f"{text}\n// saved {time.time_ns()}\n")
                log.write_text("")
                start = time.monotonic()
                done = subprocess.run(command, env=env, capture_output=True, text=True)
                wall = time.monotonic() - start
                if done.returncode not in (0, 1):
                    raise SystemExit(done.stderr[-2000:])
                parts: dict[str, float] = defaultdict(float)
                for line in log.read_text().splitlines():
                    name, given, begin, end = json.loads(line)
                    parts[step(name, given)] += end - begin
                parts["the rest: lox, make, host"] = wall - sum(parts.values())
                parts["all"] = wall
                if turn:
                    rounds.append(parts)
        finally:
            args.rule.write_text(text)
    print(f"{args.command} {args.rule}, {args.rounds} rounds, load {os.getloadavg()[0]:.2f}")
    middles = {name: statistics.median(one.get(name, 0) for one in rounds) for name in rounds[0]}
    for name, middle in sorted(middles.items(), key=lambda item: -item[1]):
        off = statistics.median(abs(one.get(name, 0) - middle) for one in rounds)
        print(f"{1000 * middle:9.0f} ± {1000 * off:5.0f}  {name}")


if __name__ == "__main__":
    main()
