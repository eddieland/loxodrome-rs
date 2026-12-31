"""Which single-number changes would the author's own examples miss?"""

from __future__ import annotations

import math
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from loxodrome.rules import core
from loxodrome.rules.fuzz.example import Drawing
from loxodrome.rules.fuzz.maps import Record

if TYPE_CHECKING:
    from loxodrome.rules.fuzz.builds import Builds
    from loxodrome.rules.fuzz.search import Search

Variants = dict[tuple[str, int, int, float], bytes | None]


def _changes(number: Record) -> tuple[float, float]:
    count = float(number["count"])
    step = 0.01 if number["of"] == "share" and 0 < abs(count) < 1 else 1
    return count + step, count - step


def _key(number: Record, other: float) -> tuple[str, int, int, float]:
    return number["file"], number["line"], number["column"], other


def rebuild(search: Search, builds: Builds, file: Path) -> Variants:
    """Build file-level edits before starting the map budget.

    The same constant may feed the judge and the declaration. Patching
    instructions alone would leave the original reach or horizon in force.
    """
    variants: Variants = {}
    if "against" not in search.checks and not search.options["faulty"]:
        for site in search.literals or []:
            if site.get("constant") and site["first"] < search.options["cases"]:
                for other in _changes(site):
                    key = _key(site, other)
                    if key not in variants:
                        variants[key] = builds.variant(file, site, other)
    return variants


def _base(number: Record, value: float) -> float:
    if not number["unit"]:
        return value
    # Quantity constructors round half away from zero in base units.
    count = value * number["factor"]
    return math.copysign(math.floor(abs(count) + 0.5), count)


def coverage(
    search: Search,
    layout: str,
    module: bytes,
    measures: list[bytes],
    times: dict[str, int],
    file: Path,
    variants: Variants,
) -> Record:
    """Check both directions separately. A surviving change is advice, never a verdict."""
    if search.literals is None:
        return {"unavailable": "module supplies no source numbers"}
    # One expression can be compiled more than once. Change all occurrences
    # of that expression together, leaving equal numbers elsewhere alone.
    unique: dict[tuple[str, int, int], Record] = {}
    for literal in search.literals:
        key = literal["file"], literal["line"], literal["column"]
        entry = unique.setdefault(key, {k: v for k, v in literal.items() if k != "site"})
        if "site" in literal:
            entry.setdefault("sites", []).append(literal["site"])
    numbers = sorted(unique.values(), key=lambda n: n["first"])
    report: Record = {"total": len(numbers), "numbers": numbers, "tested": 0, "untouched": 0}
    # Skipping a map leaves a hole in its literal's five probes. Later
    # indices still belong to their original numbers.
    # The exception sweep itself never probes a source number.
    end = search.probe_end
    probes = {}
    for number in numbers:
        first = number["first"]
        probes[first] = [i for i in range(first, min(first + 5, end)) if i not in search.refused]
        number["drawings"] = len(probes[first])
    if not numbers:
        return report
    if "against" in search.checks or search.options["faulty"]:
        report["skipped"] = "example probes run on valid maps without --against"
        return report
    if any("sites" not in n for n in numbers):
        report["skipped"] = "Rust source numbers guide maps without editable instruction offsets"
        return report
    if any("constant" not in n for n in numbers):
        report["skipped"] = "rebuild this module to distinguish file constants from local numbers"
        return report
    try:
        if not search.engine.examples_pass():
            report["skipped"] = "the original examples already disagree"
            return report
    except ValueError as error:
        report["skipped"] = str(error)
        return report
    for number in numbers:
        if not number["drawings"]:
            continue
        if number["constant"] and not any(variants.get(_key(number, other)) for other in _changes(number)):
            continue
        count = number["count"]
        accepted: list[float] = []
        number["accepted"] = accepted
        for other in _changes(number):
            if monotonic() >= search.deadline:
                report["incomplete"] = "time exhausted checking numbers"
                return report
            try:
                if number.get("constant"):
                    rebuilt = variants.get(_key(number, other))
                    if rebuilt is None:
                        continue
                    copy = rebuilt
                else:
                    copy = core.shifted(module, number["sites"], _base(number, count), _base(number, other))
                alternate = core.Fuzzer(layout, [copy], measures, times)
            except (ValueError, OverflowError) as error:
                number.setdefault("untried", []).append(str(error))
                continue
            try:
                if not alternate.examples_pass():
                    continue
            except ValueError as error:
                # The same examples ran on the original. A changed constant
                # exceeding reach or trapping is also detected by the suite.
                number.setdefault("stops", []).append({"value": other, "why": str(error)})
                continue
            accepted.append(other)
            witness = search.distinguish(alternate, probes[number["first"]])
            if witness:
                drawing = Drawing(search.layout, search.language, witness["map"])
                name = f"Fuzz {number['file']}:{number['line']} seed {search.options['seed']} case {witness['index']}"
                example = drawing.example(name, witness["expected"])
                suggestions = number.setdefault("suggestions", [])
                previous = next((s for s in suggestions if s["witness"]["map"] == witness["map"]), None)
                if previous:
                    previous["alternatives"].append(other)
                    continue
                suggestion: Record = {"example": example, "alternatives": [other], "witness": witness}
                if file.suffix in (".py", ".ts"):
                    suggestion["imports"] = drawing.imports(file.read_text(encoding="utf-8"), example)
                suggestions.append(suggestion)
        report["tested"] += int(not number.get("untried"))
        report["untouched"] += int(len(accepted) == 2)
    return report
