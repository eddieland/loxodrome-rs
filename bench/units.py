"""Time just the Python-to-Wasm compiler on the original park rules.

Run with the extension of each checkout, from its root. Give each run
its own output directory and compare the two with diff -r.
"""

import sys
from pathlib import Path
from statistics import median
from time import perf_counter

from loxodrome.rules import core
from loxodrome.rules.load import Use


def main(folder: Path) -> None:
    """Keep parsing settings, loading rules and the first compile outside the median."""
    use = Use(Path("tests/park"))
    folder.mkdir(parents=True, exist_ok=True)
    commands = []
    for rule in use.rules:
        stem = folder / rule.file.stem
        said = stem.with_suffix(".json")
        said.write_text(rule.said(use.schema))
        flags = ["--kinds", use.schema.module.__name__, str(rule.file), str(said), str(stem.with_suffix(".wasm"))]
        commands.append(flags)
    times = []
    for _ in range(12):
        start = perf_counter()
        for flags in commands:
            if core.command("compile", flags):
                raise RuntimeError(flags)
        times.append(1000 * (perf_counter() - start))
    print(f"{len(commands)} rules, median of 11 warm builds {median(times[1:]):.2f} ms")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
