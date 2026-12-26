"""Time interpreted rules on the maps written by node bench/run.mjs. Run from the root with python -m bench.answers."""

import json
import os
from contextlib import ExitStack, closing
from pathlib import Path
from statistics import median
from time import perf_counter

from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map, Outcome

ROOT = Path("target/bench")
NAMES = ("slide.gap", "post.clear", "chute.steep", "post.near", "net.tested", "pit.size")
WARM = 3


def main() -> None:
    """Time just the six calls on a loaded map. Compare answers outside the timer."""
    runs = int(os.getenv("RUNS", "11"))
    if runs < 5:
        raise ValueError("RUNS must be at least five")
    use = Use(Path("tests/park"))
    with ExitStack() as stack:
        rules = [stack.enter_context(closing(Judge(use.schema, use.rule(name)))) for name in NAMES]
        for size in ("small", "medium", "large"):
            data = json.loads((ROOT / f"{size}.json").read_text())
            expected = json.loads((ROOT / f"{size}.report.json").read_text())[0]
            samples = []
            with closing(Map.of_rows(use.schema, data)):
                for i in range(WARM + runs):
                    start = perf_counter()
                    answers = [rule.all() for rule in rules]
                    elapsed = (perf_counter() - start) * 1000
                    if i >= WARM:
                        samples.append(elapsed)
                    out = Outcome()
                    for answer in answers:
                        out.add(answer)
                    out.sorted()
                    assert out.findings == expected["findings"]
                    assert out.gaps == expected["gaps"]
                    assert not out.not_in_data and not expected["not_in_data"]
                    del answers, out
            middle = median(samples)
            noise = median(abs(ms - middle) for ms in samples)
            print(f"python {size} judge {middle:.3f} ± {noise:.3f} ms")
            (ROOT / f"{size}.python.json").write_text(json.dumps(samples))


if __name__ == "__main__":
    main()
