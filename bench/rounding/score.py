"""Read observations without rebuilding. Print every changed occurrence if requested."""

from __future__ import annotations

import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from compare import aligned, evaluate, interval, policy, whole

out = Path(__file__).parent
totals = defaultdict(Counter)
occurrences = Counter()


def score(group: str, answers: str, truth: str, other: str | None = None) -> None:
    """Accumulate the confusion counts without treating gaps as passes."""
    for i, x in enumerate(answers):
        c = totals[group, "ABCDE"[i]]
        c["n"] += 1
        c[x] += 1
        c["changed"] += x != answers[0]
        c["right"] += x == truth
        c["wrong_pass"] += x == "P" and truth == "F"
        c["false_alarm"] += x == "F" and truth == "P"
        c["open_to_decided"] += truth == "G" and x != "G"
        c["rename"] += other is not None and x != other[i]


def observations() -> None:
    """Verify the native baseline and write changed occurrences."""
    with gzip.open(out / "observations.jsonl.gz", "rt") as f, (out / "changes.csv").open("w") as changed:
        w = csv.writer(changed, lineterminator="\n")
        w.writerow("source key occurrence A B C D E full raw_base bound choices".split())
        for line in f:
            source, key, slots, ends, bound, actual, plan = json.loads(line)
            answers, truth = evaluate(key, slots, ends, bound)
            assert actual == answers[0], line
            occurrences[source, key] += 1
            package, name = source.split("/")
            rule = key.split("/")[0]
            group = "random" if name.startswith("random") else "examples" if name == "examples" else "maps"
            score(package + "/" + group, answers, truth)
            score(package + "/" + group + "/" + rule, answers, truth)
            if len(set(answers)) > 1:
                w.writerow(
                    [
                        source,
                        key,
                        occurrences[source, key],
                        *answers,
                        truth,
                        [s[-2] for s in slots],
                        bound,
                        json.dumps(ends, separators=(",", ":")),
                    ]
                )
                if "--preview" in sys.argv:
                    print(source, key, occurrences[source, key], answers)
            if plan and package == "park":
                from plane import mp, project

                d, (x, y), (u, v) = plan
                a, b = map(
                    int,
                    project((mp.mpf(y) / 10**9, mp.mpf(x) / 10**9), mp.mpf(v) / 10**9, mp.mpf(u) / 10**9).apply(
                        mp.nint
                    ),
                )
                exact = "P" if a * a + b * b >= 10**12 else "F"
                assert truth == exact
                score("pins", answers, exact)
                score("intent", answers, "P" if d >= 0 else "F")
                if d == 0:
                    score("drawn_equal", answers, "P")


def trial(sense: str, delta: float, unit: str) -> tuple[list[Any], tuple[int, int | None]]:
    """Place a reading at a signed offset from one edge."""
    direction = -1 if sense in ("Above", "AtLeast") else 1
    strict = sense in ("Above", "Below")
    factor = {"mm": 1000, "cm": 10000}[unit]
    low = 1000000 if sense == "upper" else 1500000
    high = {"lower": 2000000, "upper": 1500000}.get(sense)
    limits = (low // factor, high // factor if high else None)
    slot = ["gap_" + unit, unit, direction, strict, False, 1500000 + delta, factor]
    return slot, limits


def edges() -> None:
    """Exercise equality and both sides, then switch the unit."""
    with (out / "edges.csv").open("w") as f, (out / "explain.jsonl").open("w") as report:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("sense delta_um unit A B C D E full D_pass D_fail".split())
        for sense in ("AtMost", "AtLeast", "Below", "Above", "lower", "upper"):
            for delta in [
                -5000,
                -4999,
                -600,
                -500,
                -499,
                -300,
                -160,
                -30,
                -1,
                0,
                1,
                30,
                160,
                300,
                499,
                500,
                600,
                4999,
                5000,
            ]:
                pair = []
                for unit in ("mm", "cm"):
                    slot, limits = trial(sense, delta, unit)
                    rule = "edge"  # E chooses a fixed mm step for this synthetic question.
                    answers, truth = evaluate(rule, [slot], [[[limits]]], 0)
                    pair.append(answers)
                    w.writerow(
                        [
                            sense,
                            delta,
                            unit,
                            *answers,
                            truth,
                            *[interval("D", rule, slot, limits, 0, tie) for tie in ("pass", "fail")],
                        ]
                    )
                    if delta in (0, 30, 300, 500) and unit == "mm":
                        for mode, answer in zip("ABCDE", answers, strict=True):
                            step, tol, error = policy(mode, rule, slot)
                            raw = slot[-2]
                            record = dict(
                                mode=mode,
                                sense=sense,
                                raw_um=raw,
                                limit_mm=limits,
                                step_um=step,
                                allowance_um=tol,
                                uncertainty_um=error,
                                compared_um=whole(raw / step) * step if step else raw,
                                possible_um=[raw - error, raw + error],
                                answer=answer,
                            )
                            report.write(json.dumps(record) + "\n")
                score("mm", pair[0], truth, pair[1])
                score("cm", pair[1], truth, pair[0])


def checks() -> None:
    """Check bound, range and selector invariants."""
    assert not aligned(10000, 1000, 1500, (500, 2000))
    assert aligned(1000, 1000, 1500, (500, 2000))
    assert aligned(10000, 1000, 1500, None)
    assert not aligned(10000, 1000, 1501, None)
    assert whole(1501 / 10) * 10 < 1501
    for sense, lower, upper in [
        ("AtMost", "G", "P"),
        ("AtLeast", "P", "G"),
        ("Below", "F", "G"),
        ("Above", "G", "F"),
        ("lower", "G", "P"),
        ("upper", "P", "G"),
    ]:
        slot, limits = trial(sense, 0, "mm")
        assert [interval("B", "test", slot, limits, b) for b in (1, -1)] == [lower, upper]
    # Alternate breaches prove a finding. A single uncertain bound need not force a gap.
    s, _ = trial("AtMost", 0, "mm")
    for bound in (0, 1):
        cases = [[(1400, None), (1600, None)], [(1600, None), (1400, None)]]
        assert evaluate("test", [s, s], [cases], bound)[0] == "FFFFF"
    assert evaluate("test", [s], [[[None], [(1400, None)]]], 0)[0] == "GGGGG"
    assert whole(-0.5) == -1 and whole(0.5) == 1


if __name__ == "__main__":
    checks()
    edges()
    observations()
    with (out / "scores.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        cols = "n P F G changed right wrong_pass false_alarm open_to_decided rename".split()
        w.writerow(["set", "policy", *cols])
        for (group, mode), c in sorted(totals.items()):
            row = [group, mode, *[c[k] for k in cols]]
            w.writerow(row)
            if group.count("/") < 2:
                print(*row)
