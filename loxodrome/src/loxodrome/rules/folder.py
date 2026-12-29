"""Build Python rules together. A bad source must not hide any unrelated verdict."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome import _loxodrome_rs
from loxodrome.rules import core
from loxodrome.rules.errors import NEAREST, SchemaError
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.schema import Schema

# Bound the type checker's working set and the size of a retry after a bad file.
_BATCH = 64


class Folder:
    """Share the schema and tools. Cache successful compiles only, never verdicts."""

    def __init__(self, use: Path, files: list[Path], validate: Callable[[list[Path]], int]) -> None:
        self.errors: dict[Path, str] = {}
        self.reused = 0
        self.compiler = _digest(Path(_loxodrome_rs.__file__))
        python = [f for f in files if f.suffix == ".py"]
        self.rules: dict[Path, Loaded] = {}
        self.ids: dict[Path, str] = {}
        if python:
            for start in range(0, len(python), _BATCH):
                _check(python[start : start + _BATCH], validate, self.errors)
            with redirect_stdout(sys.stderr):
                loaded = Use.collect(use, self.errors)
            self.schema = loaded.schema
            self.rules = {r.file: r for r in loaded.rules}
            self.ids = loaded.ids

    def compile(self, file: Path, base: Path, module: Path, lines: bool) -> None:
        """Keep the actual source closure, settings, schema, budget and compiler in the key."""
        one = self.rules[file]
        if not isinstance(one.examples, (list, tuple)):
            raise SchemaError("give a list of examples in EXAMPLES")
        declared = one.said(self.schema)
        inputs = [self.compiler, core.compiler_sources(str(file)), declared, one.times, lines]
        key = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
        stamp = Path(f"{base}.cache")
        if stamp.is_file() and module.is_file() and stamp.read_bytes() == (key + _digest(module)).encode():
            self.reused += 1
            return
        said = Path(f"{base}.said.json")
        said.write_text(declared + "\n", encoding="utf-8")
        flags = ["--lines"] if lines else []
        # Replace the module only after compilation. A blocked output path is a setup error.
        with TemporaryDirectory(dir=module.parent) as temporary:
            built = Path(temporary) / module.name
            if core.command("compile", [*flags, str(file), str(said), str(built), str(one.times)]):
                raise SchemaError("compilation failed, see compiler diagnostic")
            built.replace(module)
        stamp.write_text(key + _digest(module))

    def select(self, files: list[Path], names: list[str]) -> list[Path]:
        """Resolve filters after validation so a rejected duplicate cannot hide."""
        chosen = []
        for name in names:
            matches = [file for file in files if self.ids.get(file) == name or file == Path(name)]
            if not matches:
                raise SchemaError(f"there is no rule {name}. There are: {', '.join(self.ids.values())}")
            chosen.extend(matches)
        return list(dict.fromkeys(chosen))

    def checked(self, schema: Schema, files: list[Path], work: Path, args: list[str]) -> int:
        """Require both the judge's admission checks and the original Python examples."""
        from loxodrome.rules.check import check

        print(f"schema {schema.name} {schema.version}: {len(schema.kinds)} kinds, {len(schema.properties)} properties")
        try:
            stopped = core.check_files(args)
        except ValueError as error:
            raise SchemaError(str(error)) from None
        failed = False
        for file in files:
            name = self.ids.get(file, str(file))
            module = str(work / f"{file.stem}.wasm")
            why = self.errors.get(file, stopped.pop(module, None))
            if why is not None:
                print(f"FAILS {name} ({file}): {why}")
                failed = True
                continue
            rule = self.rules[file]
            wrong = check(schema, rule)
            failed |= bool(wrong)
            print(f"{'FAILS' if wrong else 'ok   '} {name}: {len(rule.examples)} examples")
            for text in wrong:
                print(f"      {text}")
        for why in stopped.values():
            print(f"FAILS {why}")
        return int(failed or bool(stopped))

    def stopped(self) -> list[dict[str, str | None]]:
        """Use the report's ordinary stopped list, including the source for failed imports."""
        return [
            {"file": str(path), "rule": self.ids.get(path), "why": why} for path, why in sorted(self.errors.items())
        ]


def _digest(module: Path) -> str:
    digest = hashlib.sha256()
    with module.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _check(files: list[Path], validate: Callable[[list[Path]], int], errors: dict[Path, str]) -> None:
    """Recheck the surviving group. A syntax error can stop mypy before it reaches other files."""
    while files:
        with redirect_stderr(StringIO()) as log:
            status = validate(files)
        output = log.getvalue()
        if not status:
            print(output, end="", file=sys.stderr)
            return
        if NEAREST in output:
            print(NEAREST, file=sys.stderr)
        known = {str(file): file for file in files}
        for line in output.splitlines():
            name, _, message = line.partition(":")
            if name in known and "note:" not in message:
                errors.setdefault(known[name], line)
        remaining = [f for f in files if f not in errors]
        if len(remaining) == len(files):
            # Split only to trace a diagnostic in an imported helper to its callers.
            # Retrying a failed tool once per rule would blame every file.
            if not any(
                line.partition(":")[0].endswith((".py", ".pyi")) and " error:" in line for line in output.splitlines()
            ):
                raise SchemaError(output.strip() or f"rule validation failed with exit {status}")
            if len(files) == 1:
                errors[files[0]] = output.strip()
            else:
                middle = len(files) // 2
                _check(files[:middle], validate, errors)
                _check(files[middle:], validate, errors)
            return
        files = remaining


def tried(args: list[str], modules: list[Path], measures: list[Path], folder: Folder, machine: bool) -> int:
    """Run the same checks and branch coverage as try FILE. Only retain one report at a time."""
    failed = bool(folder.errors)
    if machine:
        print('{"rules": [')
    for index, module in enumerate(modules):
        invocation = [*args, str(module), *map(str, measures)]
        # The native session keeps slots even after dropping each example map.
        # End its thread before starting the next rule. Keep output in file order.
        with ThreadPoolExecutor(max_workers=1) as worker:
            if machine:
                report = worker.submit(core.try_files, invocation).result()
                print("," if index else "", report)
                failed |= bool(json.loads(report).get("wrong"))
            else:
                failed |= bool(worker.submit(core.command, "try", invocation).result())
    if machine:
        print('], "stopped":', json.dumps(folder.stopped()), "}")
    return int(failed)
