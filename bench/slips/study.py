"""Compare single slips with the examples and the guided --against search."""

import argparse
import ast
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from edits import slips
from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.fuzz.example import Drawing, UnplacedFinding
from loxodrome.rules.fuzz.maps import Record
from loxodrome.rules.fuzz.search import CHECKS, Search
from loxodrome.rules.load import printed

from page import page, summary

PARK = Path("tests/park")
PLAIN = Path("tests/plain")


def reduce_again(search: Search, failure: Record) -> Record:
    """Try smaller maps even if e.g. two different failures become a pass and a failure."""

    def visible(result: Record) -> bool:
        def asserted(pairs: list) -> list:
            return [pair for pair in pairs if pair[0] not in ("passed", "skip", "count")]

        return any(asserted(d["actual"]) != asserted(d["expected"]) for d in result["differences"])

    require_visible = visible(failure)
    attempts = failure["attempts"]
    index = failure["index"]
    data = failure["map"]
    while True:
        for smaller in search.layout.smaller(data):
            attempts += 1
            before = search._judge(smaller)
            if before["invalid"] or before.get("stopped"):
                continue
            other = search._check(smaller, before, "against")
            if other and other.get("differences") and (not require_visible or visible(other)):
                failure, data = other, smaller
                break
        else:
            return failure | dict(index=index, map=data, minimal=True, attempts=attempts)


class Study:
    """Share only the schema and measurement build across rules."""

    def __init__(self, work: Path, cases: int, seed: int) -> None:
        self.builds = Builds(work)
        self.builds.stage(PARK)
        root = self.builds.root / PARK
        self.layout = printed("layout", root / "schema.toml")
        self.measures = [p.read_bytes() for p in sorted((root / "measures").glob("*.wasm"))]
        self.times = {k: v[0] for k, v in core.budgets(str(root / "budgets.toml")).items()}
        self.options = dict(
            progress=str(work / "progress"),
            seed=seed,
            cases=cases,
            automatic=True,
            skip=CHECKS,
            allowed=[],
            faulty=False,
            tolerance_mm=0.0,
        )

    def compile(self, file: Path, source: str) -> bytes:
        """Force a fresh import even for two edits with the same byte count."""
        (self.builds.root / file).write_text(source)
        sys.modules.pop(".".join(file.with_suffix("").parts), None)
        return self.builds.module(file)

    def passes(self, module: bytes) -> bool:
        """Run the embedded drawings with the same host as fuzz's number probes."""
        return core.Fuzzer(self.layout, [module], self.measures, self.times).examples_pass()

    def compare(self, file: Path, original: bytes, changed: bytes, source: str) -> Record:
        """Keep the original as reference so suggested examples expect its answer."""
        search = Search(self.layout, [changed, original], self.measures, self.times, file.name, self.options)
        report = search.run()
        row = {k: report[k] for k in ("cases", "refused", "exceptions", "incomplete", "first_refusal") if k in report}
        failure = report.get("failure")
        if not failure:
            return row | {"status": "incomplete" if "incomplete" in report else "unresolved"}
        if not failure.get("differences") or not failure.get("minimal") or "incomplete" in report:
            return row | {"status": "incomplete", "failure": failure}
        failure = reduce_again(search, failure)
        drawing = Drawing(search.layout, search.language, failure["map"])
        try:
            example = drawing.example("Two readings", failure["expected"])
            row.update(example=example, imports=drawing.imports(source, example))
        except UnplacedFinding as error:
            row["reason"] = str(error)
        return row | {"status": "missed", "failure": failure}

    def replay(self, file: Path, source: str, changed: str, row: Record) -> bool:
        """Require the proposed Example to pass the original and catch this edit."""

        def with_example(text: str) -> bytes:
            imports = "\n".join(row["imports"])
            head, sep, tail = text.partition("EXAMPLES = [")
            if not sep:
                raise ValueError("expected a literal EXAMPLES list")
            return self.compile(file, imports + "\n" + head + sep + "\n" + row["example"] + tail)

        try:
            return self.passes(with_example(source)) and not self.passes(with_example(changed))
        except (SchemaError, ValueError) as error:
            row["replay_error"] = str(error)
            return False

    def run(self, path: Path) -> Record:
        """Place either dialect beside the park schema with its own settings."""
        start = perf_counter()
        source = path.read_text()
        file = PARK / "rules" / path.name
        settings = path.with_suffix(".toml")
        copy = (self.builds.root / file).with_suffix(".toml")
        if settings.exists():
            copy.write_bytes(settings.read_bytes())
        else:
            copy.unlink(missing_ok=True)
        original = self.compile(file, source)
        if not self.passes(original):
            raise ValueError(f"{path} already fails its examples")
        rows = []
        for edit in slips(source):
            row = dict(kind=edit.kind, line=edit.line, change=edit.change)
            rows.append(row)
            try:
                changed = self.compile(file, edit.source)
            except SchemaError as error:
                row.update(status="rejected", reason=str(error))
                continue
            host = core.Fuzzer(self.layout, [changed], self.measures, self.times)
            try:
                passed = host.examples_pass()
            except ValueError as error:
                row.update(status="caught", stop=str(error))
                continue
            if passed:
                row.update(self.compare(file, original, changed, source))
                if row.get("example"):
                    row["verified"] = self.replay(file, source, edit.source, row)
            else:
                row.update(status="caught")
        rule = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.decorator_list)
        return dict(
            title=(ast.get_docstring(rule) or rule.name).splitlines()[0],
            file=str(path),
            seconds=round(perf_counter() - start, 3),
            seed=self.options["seed"],
            cases=self.options["cases"],
            slips=rows,
        )


def main() -> None:
    """Run one or more trusted rules from the repository root."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rules", nargs="*", type=Path)
    parser.add_argument("--cases", type=int, default=64)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=Path("target/slips"))
    args = parser.parse_args()
    files = [p for folder in (PARK, PLAIN) for p in sorted(folder.glob("rules/*.py"))]
    if args.cases < 1 or any(p not in files for p in args.rules):
        parser.error("give a positive case count and relative paths under tests/{park,plain}/rules")
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        study = Study(Path(tmp), args.cases, args.seed)
        reports = []
        for path in args.rules or files:
            report = study.run(path)
            name = f"{path.parent.parent.name}-{path.stem}"
            (args.out / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n")
            reports.append(report)
            (args.out / f"{name}.txt").write_text(page(report))
            if len(args.rules) == 1:
                print(page(report))
            else:
                print(name, report["seconds"], flush=True, file=sys.stderr)
        if len(reports) > 1:
            print(summary(reports), end="")


if __name__ == "__main__":
    main()
