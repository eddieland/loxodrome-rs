"""Recheck comparison arithmetic, including signed ties, across three runtimes."""

from __future__ import annotations

import gzip
import json
import struct
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from compare import interval, policy, whole
from score import trial

out = Path(__file__).parent


def cases() -> Iterator[tuple[Any, ...]]:
    """Yield individual scalar tests from observations and signed ties."""
    with gzip.open(out / "observations.jsonl.gz", "rt") as stream:
        for row in stream:
            _, key, slots, ends, bound, _, _ = json.loads(row)
            for end in ends:
                for case in end:
                    for i, (slot, limits) in enumerate(zip(slots, case, strict=True)):
                        if limits:
                            yield key.split("/")[0], slot, limits, bound if i == 0 else 0
    for sense in ("Below", "Above", "AtMost", "AtLeast", "lower", "upper"):
        for shift in [-3000, -1500, 0]:
            for offset in [-500.0001, -500, -499.9999, -160, -0.1, 0, 0.1, 160, 499.9999, 500, 500.0001]:
                slot, (lo, hi) = trial(sense, offset, "mm")
                slot[-2] += shift * 1000
                for bound in (-1, 0, 1):
                    yield "edge", slot, (lo + shift, None if hi is None else hi + shift), bound


def vectors() -> Iterator[str]:
    """Encode inputs and expected value bits for independent runners."""
    for rule, slot, limits, bound in cases():
        for mode in "ABCDE":
            step, tol, error = policy(mode, rule, slot)
            _, _, direction, strict, _, value, factor = slot
            lo, hi = limits
            v = whole(value / step) * step if step else value
            data = [
                value,
                lo * factor,
                lo * factor if hi is None else hi * factor,
                direction,
                int(strict),
                bound,
                step,
                tol,
                error,
            ]
            bits = struct.pack(">d", v).hex() if v else "0000000000000000"
            yield " ".join(map(str, data)) + " " + interval(mode, rule, slot, limits, bound) + " " + bits


rows = sorted(set(vectors()))
data = "\n".join(rows) + "\n"
subprocess.run(["rustc", out / "scalar.rs", "-o", "target/scalar"], check=True)
for command in (["target/scalar"], ["node", out / "scalar.mjs"]):
    subprocess.run(command, text=True, input=data, check=True)
(out / "scalar.txt").write_text(
    f"{len(rows)} scalar comparisons agree on bits (zero normalized) and verdict in Python, Rust and Node.\n"
)
