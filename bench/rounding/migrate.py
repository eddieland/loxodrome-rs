"""Pin the observed old policy and exercise an equivalent finer spelling of every setting."""

from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

from compare import CHOICES, decide

out = Path(__file__).parent
pinned = {}
totals = Counter()
finer = {"mm": "um", "m": "um", "kg": "g", "deg": "mdeg"}

with gzip.open(out / "observations.jsonl.gz", "rt") as stream:
    for line in stream:
        source, key, slots, ends, bound, actual, _ = json.loads(line)
        rule = key.split("/")[0]
        for name, unit, _, _, exact, _, _ in slots:
            if unit:
                choice = "full" if exact else "nearest " + unit
                assert pinned.setdefault(rule, {}).setdefault(name, choice) == choice
        # Keep explicit choices with the same logical limit during renaming.
        CHOICES.update(pinned)
        assert decide("E", rule, slots, ends, bound) == actual
        totals["compared"] += 1
        if not any(s[1] for s in slots):
            continue
        totals["with_quantity"] += 1
        before = {mode: decide(mode, rule, slots, ends, bound) for mode in "ABCDE"}
        for i, s in enumerate(slots):
            if not s[1]:
                continue
            for end in ends:
                for case in end:
                    if case[i]:
                        case[i] = [None if n is None else n * s[-1] for n in case[i]]
            s[1], s[-1] = finer[s[1]], 1
        for mode in ("A", "B", "C", "D", "E"):
            after = decide(mode, rule, slots, ends, bound)
            if mode == "E":
                assert after == actual
            totals[mode + "_rename_changes"] += after != before[mode]
            if mode != "A":
                assert after == before[mode]

(out / "pinned.json").write_text(json.dumps(dict(counts=totals, choices=pinned), indent=2, sort_keys=True) + "\n")
