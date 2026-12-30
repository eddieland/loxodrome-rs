"""Time the interpreted rule. Use baseline Python for the experimental per-thing helper."""

from __future__ import annotations

import hashlib
import json
import resource
import sys
from contextlib import ExitStack, closing
from functools import cache
from pathlib import Path
from statistics import median
from time import process_time

from loxodrome.rules import Length, Measured, mm, paired_gap
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from bench.answers import NAMES


def main() -> None:
    """One process per implementation and map, so RSS includes one map."""
    mode, name, runs = sys.argv[1:]
    if mode not in ("baseline", "helper", "engine") or (name == "original" and mode == "helper"):
        raise ValueError("Choose baseline, helper (width only) or engine")
    use = Use(Path("tests/park" if name == "original" else "bench/width"))
    data = (Path("target/width") / f"{name}.json").read_text()
    # A host-owned memo for a known pure function on these complete maps.
    # Do not put this in a rule. Hits skip reads, and a general function
    # could depend on the current judgement.
    if name != "original":
        from bench.width.kinds import Walk

    @cache
    def width(walk: Walk) -> Length:
        return paired_gap(walk.left, walk.right).mean()

    def compare(walk: Walk) -> Measured:
        worst = mm(0)
        own = width(walk)
        for other in walk.beside:
            worst = max(worst, abs(own - width(other)))
        return Measured(worst).at(walk.left[0].start())

    sources = [use.rule(key) for key in (NAMES if name == "original" else ("walk.odd_width",))]
    if mode == "helper":
        sources[0].judge = compare
    with ExitStack() as stack:
        on = stack.enter_context(closing(Map.of_rows(use.schema, data)))
        judges = [stack.enter_context(closing(Judge(use.schema, source))) for source in sources]
        assert not on.findings
        samples = []
        expected = None
        for _ in range(int(runs) + 1):
            start = process_time()
            out = [judge.all() for judge in judges]
            size = width.cache_info().currsize
            width.cache_clear()
            samples.append((process_time() - start) * 1000)
            if name != "original":
                assert not out[0].gaps and not out[0].not_in_data
            digest = hashlib.sha256(
                json.dumps([vars(one) for one in out] if name == "original" else vars(out[0]), sort_keys=True).encode()
            ).hexdigest()
            if expected is None:
                expected = digest
            assert digest == expected
            del out
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(mode, name, median(samples[1:]), rss, size, expected, samples, flush=True)


if __name__ == "__main__":
    main()
