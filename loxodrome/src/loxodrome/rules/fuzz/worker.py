"""Isolate imports and the lifetime of guest modules to one source."""

from __future__ import annotations

import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from time import monotonic
from typing import TextIO

from loxodrome.rules import build, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import compare, numbers
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.fuzz.builds import _module as _module
from loxodrome.rules.fuzz.example import Drawing, UnplacedFinding
from loxodrome.rules.fuzz.maps import Record
from loxodrome.rules.fuzz.search import Search
from loxodrome.rules.load import printed


def exercise(file: Path, options: Record, output: TextIO) -> Record:
    """Build every input before the parent starts the search clock."""
    use = build._relative(Path(options["schema"])).parent if options.get("schema") else file.parent.parent
    builds = Builds(Path(options["work"]))
    builds.stage(use)
    root = builds.root / use
    layout = printed("layout", root / "schema.toml")
    modules = [builds.module(file)]
    if options.get("reference"):
        modules.append(builds.module(Path(options["reference"])))
    measures = [p.read_bytes() for p in sorted((root / "measures").glob("*.wasm"))]
    times = {k: v[0] for k, v in core.budgets(str(root / "budgets.toml")).items()}
    search = Search(layout, modules, measures, times, file.name, options)
    variants = numbers.rebuild(search, builds, file)
    print(json.dumps({"ready": search.id}), file=output, flush=True)
    if not sys.stdin.readline():
        raise SchemaError("search cancelled")
    seconds = options["seconds"]
    search.deadline = monotonic() + seconds - min(0.05, seconds / 10)
    try:
        report = search.run()
        if search.command:
            try:
                search.command.finish(search.deadline)
            except SchemaError as error:
                report["incomplete"] = str(error)
    finally:
        if search.command:
            search.command.close()
    if failure := report.get("failure"):
        name = f"Fuzz {failure['check']} seed {options['seed']} case {failure['index']}"
        expected = failure["expected"]
        # Only the original map is a valid Example when the transformation
        # itself broke validity. Keep the changed map in the report.
        invalid_change = failure.get("change", {}).get("part") == "validity"
        if not invalid_change and (undo := failure.get("undo")):
            expected = compare.answers(expected, {old: new for new, old in undo.items()})
            if "change" in failure and expected["passed"] != sorted(failure["actual"].get("passed", [])):
                failure["hint"] = (
                    "First check the recorded fuzz answers. In --json, use failure.undo to map the ids in "
                    "failure.actual.passed back to their original names, then compare with failure.expected.passed. "
                    "Renaming can reorder tied neighbours or reverse links. "
                    "A bad example stops judge even with --record-passes."
                )
        final = failure.get("changed", failure["map"])
        if failure["check"] == "window" or invalid_change:
            # Example syntax describes a complete map. The accompanying
            # window and its retained ids reproduce the second judgement.
            final = failure["map"]
        if failure["check"] == "omit" and failure.get("keys"):
            # An explicit pass that hides a finding needs a gap, even if
            # both versions made the same mistake.
            if len(modules) == 2 and not search.branches.asks_known():
                expected = json.loads(search.engine.run(json.dumps(final), "against", "", [[], []]))
            else:
                expected = _gaps(search, failure)
                failure["proposed_gap"] = True
        drawing = Drawing(search.layout, search.language, final)
        try:
            failure["example"] = drawing.example(name, expected)
        except UnplacedFinding as error:
            # Keep the map and both answers. No pasteable example exists for this witness.
            failure["example"] = ""
            reason = f"example replay refused for {error}"
            report["incomplete"] = f"{report['incomplete']}. {reason}" if "incomplete" in report else reason
        else:
            if file.suffix in (".py", ".ts"):
                failure["imports"] = drawing.imports(file.read_text(encoding="utf-8"), failure["example"])
    report["literals"] = numbers.coverage(search, layout, modules[0], measures, times, file, report["cases"], variants)
    return report


def _gaps(search: Search, failure: Record) -> Record:
    """Propose a gap for each affected judgement, keeping unrelated answers."""
    after, changed = failure["actual"], failure["changed"]
    omitted = failure["omitted"]
    reason = "missing_height" if omitted.endswith("].height") else "missing_value"
    for table, i, row in search.layout.rows(failure["map"]):
        for name in row.keys() - changed[table][i].keys():
            if search.layout.fields[table][name]["link"]:
                reason = "missing_link"
    keys = failure["keys"]
    return {
        "findings": [f for f in after["findings"] if f["key"] not in keys],
        "gaps": [*after["gaps"], *({"key": key, "reason": reason} for key in keys)],
    }


if __name__ == "__main__":
    try:
        output = sys.stdout
        with redirect_stdout(sys.stderr):
            result = exercise(Path(sys.argv[1]), json.loads(sys.stdin.readline()), output)
    except (ValueError, SchemaError, OSError, subprocess.CalledProcessError) as error:
        result = {"error": str(error)}
    print(json.dumps(result))
