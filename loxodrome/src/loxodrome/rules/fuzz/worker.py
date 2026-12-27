"""Isolate imports and the lifetime of guest modules to one source."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

from loxodrome.rules import build, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import compare, numbers
from loxodrome.rules.fuzz.example import Drawing
from loxodrome.rules.fuzz.maps import Record
from loxodrome.rules.fuzz.search import Search
from loxodrome.rules.load import schema_at


def _make(target: str, value: Path) -> None:
    # Pass only ordinary checkout paths to Make recipes that expand rule=.
    if not re.fullmatch(r"[a-zA-Z0-9_./-]+", value.as_posix()):
        raise SchemaError(f"cannot build this path with make {value}")
    if not Path("typescript/build.mjs").is_file():
        raise SchemaError("use a loxodrome checkout for Rust, TypeScript and custom measurements")
    variable = "use" if target == "own-measures" else "rule"
    args = ["make", "-s", "--no-print-directory", target, f"{variable}={value}"]
    if target == "foreign-lines":
        args.append(f"profiling=target/fuzz/{value.parent.parent}")
    subprocess.run(args, stdout=sys.stderr, check=True)


def _module(file: Path) -> bytes:
    if file.suffix == ".wasm":
        return file.read_bytes()
    file = build._relative(file)
    if file.parent.name != "rules" or not file.is_file() or file.suffix not in (".rs", ".py", ".ts"):
        raise SchemaError(f"give a rule under rules/ beside schema.toml, got {file}")
    use = file.parent.parent
    work = Path("target", "fuzz", use)
    work.mkdir(parents=True, exist_ok=True)
    base = work / file.name
    module = Path(f"{base}.wasm")
    if file.suffix == ".py":
        if build._compile(use, file, base, module, True):
            raise SchemaError(f"could not build {file}")
    else:
        _make("foreign-lines", file)
    return module.read_bytes()


def exercise(file: Path, options: Record) -> Record:
    """Compile with lines so a missing side can point back to its source."""
    use = build._relative(Path(options["schema"])).parent if options.get("schema") else file.parent.parent
    if (use / "measures/Cargo.toml").is_file() and not any((use / "measures").glob("*.wasm")):
        _make("own-measures", use)
    layout = schema_at(use).layout
    modules = [_module(file)]
    if options.get("reference"):
        modules.append(_module(Path(options["reference"])))
    measures = [p.read_bytes() for p in sorted((use / "measures").glob("*.wasm"))]
    times = {k: v[0] for k, v in core.budgets(str(use / "budgets.toml")).items()}
    search = Search(layout, modules, measures, times, file.name, options)
    report = search.run()
    if failure := report.get("failure"):
        name = f"Fuzz {failure['check']} seed {options['seed']} case {failure['index']}"
        expected = failure["expected"]
        if undo := failure.get("undo"):
            expected = compare.answers(expected, {old: new for new, old in undo.items()})
        final = failure.get("changed", failure["map"])
        if failure["check"] == "window":
            # Example syntax describes a complete map. The accompanying
            # window and its retained ids reproduce the second judgement.
            final = failure["map"]
        if failure["check"] == "omit" and failure.get("keys"):
            # After omission, the original finding may no longer be
            # knowable. Prefer the reference on that very map.
            if len(modules) == 2:
                expected = json.loads(search.engine.run(json.dumps(final), "against", "", [[], []]))
            else:
                expected = _gaps(search, failure)
                failure["proposed_gap"] = True
        drawing = Drawing(search.layout, search.language, final)
        failure["example"] = drawing.example(name, expected)
        if file.suffix in (".py", ".ts"):
            failure["imports"] = drawing.imports(file.read_text(encoding="utf-8"), failure["example"])
    report["literals"] = numbers.coverage(search, layout, modules[0], measures, times, file, report["cases"])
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
    keys = sorted({key.partition("@")[0] for key in failure["keys"]})
    return {
        "findings": [f for f in after["findings"] if f["key"].partition("@")[0] not in keys],
        "gaps": [*after["gaps"], *({"key": key, "reason": reason} for key in keys)],
    }


if __name__ == "__main__":
    try:
        with redirect_stdout(sys.stderr):
            result = exercise(Path(sys.argv[1]), json.load(sys.stdin))
    except (ValueError, SchemaError, OSError, subprocess.CalledProcessError) as error:
        result = {"error": str(error)}
    print(json.dumps(result))
