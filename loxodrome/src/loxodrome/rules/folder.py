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
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded, Sources, Use
from loxodrome.rules.schema import Schema

# Bound the type checker's working set and the size of a retry after a bad file.
_BATCH = 64


def _version(file: Path) -> tuple[int, ...]:
    """Detect saves, including replacements and edits that restore the mtime."""
    stat = file.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _changed(versions: dict[Path, tuple[int, ...]]) -> Path | None:
    return next((file for file, old in versions.items() if _version(file) != old), None)


class Folder:
    """Share the schema and tools. Cache successful compiles only, never verdicts."""

    def __init__(
        self,
        use: Path,
        files: list[Path],
        validate: Callable[[list[Path]], int],
        schema: Schema,
        edits: dict[str, str] | None = None,
    ) -> None:
        self.edits = edits
        self.errors: dict[Path, str] = {}
        self.reused = 0
        self.compiler = _digest(Path(_loxodrome_rs.__file__))
        python = [f for f in files if f.suffix == ".py"]
        self.rules: dict[Path, Loaded] = {}
        self.ids: dict[Path, str] = {}
        if python:
            versions = {}
            for _ in range(2):
                self.errors.clear()
                if edits is not None:
                    # Read once per source version. The importer, compiler,
                    # cache key and report all use this same prepared text.
                    versions = {file: _version(file) for file in python}
                    edits.clear()
                    for file in python:
                        try:
                            edits[str(file.resolve())] = file.read_bytes().decode()
                        except (OSError, UnicodeDecodeError) as error:
                            self.errors[file] = str(error)
                for start in range(0, len(python), _BATCH):
                    group = [p for p in python[start : start + _BATCH] if p not in self.errors]
                    _check(group, validate, self.errors)
                if not (changed := _changed(versions)):
                    break
            else:
                raise SchemaError(f"{changed} changed during validation. Run again after saving.")
            sources = Sources(python, edits) if edits is not None else None
            with redirect_stdout(sys.stderr):
                loaded = Use.collect(use, self.errors, schema=schema, sources=sources)
            if changed := _changed(versions):
                raise SchemaError(f"{changed} changed during import. Run again after saving.")
            self.schema = loaded.schema
            self.rules = {r.file: r for r in loaded.rules}
            self.ids = loaded.ids

    def compile(self, file: Path, base: Path, module: Path, lines: bool, *, publish: bool = True) -> bytes | None:
        """Keep the actual source closure, settings, schema, budget and compiler in the key."""
        one = self.rules[file]
        declared = one.said(self.schema)
        files = core.compiler_sources(str(file), self.edits)
        inputs = [self.compiler, files, declared, one.times, lines]
        key = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
        stamp = Path(f"{base}.cache")
        if stamp.is_file() and module.is_file():
            data = module.read_bytes()
            if stamp.read_bytes() == (key + hashlib.sha256(data).hexdigest()).encode():
                self.reused += 1
                return data if self.edits is not None else None
        if publish:
            Path(f"{base}.said.json").write_text(declared + "\n", encoding="utf-8")
        try:
            data = core.compile_sources(files, declared, one.times, lines)
        except ValueError as error:
            print(f"lox-compile: {error}", file=sys.stderr)
            raise SchemaError("compilation failed, see compiler diagnostic") from None
        if not publish:
            return data
        # Replace the module only after compilation. A blocked output path is a setup error.
        with TemporaryDirectory(dir=module.parent) as temporary:
            built = Path(temporary) / module.name
            built.write_bytes(data)
            built.replace(module)
        stamp.write_text(key + hashlib.sha256(data).hexdigest())
        return data if self.edits is not None else None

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
