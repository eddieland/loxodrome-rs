"""Build Python rules together. A bad source must not hide any unrelated verdict."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from stat import S_IMODE
from typing import Any
from uuid import uuid4

from loxodrome import _loxodrome_rs
from loxodrome.rules import core
from loxodrome.rules.errors import NEAREST, SchemaError
from loxodrome.rules.load import Loaded, Use

# Bound the type checker's working set and the size of a retry after a bad file.
_BATCH = 320


@dataclass
class _Output:
    path: Path
    destination: Path
    mode: int | None = None

    def publish(self) -> None:
        if self.path != self.destination:
            if self.mode is not None:
                self.path.chmod(self.mode)
            self.path.replace(self.destination)


@contextmanager
def pending(path: Path) -> Iterator[_Output]:
    """Stage beside the actual output when its directory permits new files."""
    try:
        mode = S_IMODE(path.stat().st_mode)
        # A writable directory alone would let rename bypass a read-only file.
        if not mode & 0o222:
            raise PermissionError(f"{path} is read-only")
        os.close(os.open(path, os.O_WRONLY))
    except FileNotFoundError:
        mode = None

    if path.is_symlink():
        path = path.resolve()
    temporary = path.with_name(f".{uuid4().hex}.tmp")
    try:
        temporary.touch(mode=0o600 if mode is not None else 0o666, exist_ok=False)
    except OSError:
        # An existing file may still be writable in place.
        yield _Output(path, path)
        return
    try:
        yield _Output(temporary, path, mode)
    finally:
        temporary.unlink(missing_ok=True)


def write_text(path: Path, text: str) -> None:
    """Let another command read the complete previous file until this one is ready."""
    with pending(path) as temporary:
        temporary.path.write_text(text, encoding="utf-8")
        temporary.publish()


def compile_rule(
    file: Path, base: Path, module: Path, declared: str, times: int, flags: list[str], key: str | None = None
) -> int:
    """Compile our own declaration and stamp the bytes we built, even if another build finishes first."""
    said = Path(f"{base}.said.json")
    with pending(said) as declaration, pending(module) as built:
        declaration.path.write_text(declared + "\n", encoding="utf-8")
        status = core.command("compile", [*flags, str(file), str(declaration.path), str(built.path), str(times)])
        if status:
            return status
        if key is not None:
            key += _digest(built.path)
        declaration.publish()
        built.publish()
        if key is not None:
            write_text(Path(f"{base}.cache"), key)
    return 0


class Folder:
    """Share the schema and tools. Cache successful compiles only, never verdicts."""

    def __init__(
        self, use: Path, files: list[Path], validate: Callable[[list[Path]], int], *, loaded: Use | None = None
    ) -> None:
        self.errors: dict[Path, str] = {}
        self.reused = 0
        self.compiler = _digest(Path(_loxodrome_rs.__file__))
        python = [f for f in files if f.suffix == ".py"]
        self.rules: dict[Path, Loaded] = {}
        self.ids: dict[Path, str] = {}
        if python:
            for start in range(0, len(python), _BATCH):
                _check(python[start : start + _BATCH], validate, self.errors)
            if loaded is not None:
                rules = {use / "rules" / r.file.name: r for r in loaded.rules}
                if all(rules[file].source == core.digest(file.read_bytes()) for file in python):
                    self.schema, self.rules, self.ids = loaded.schema, rules, loaded.ids
                    return
                # Even an unchanged rule can import a definition that Ruff edited.
                loaded.forget_rules()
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
        flags = ["--lines"] if lines else []
        flags.extend(["--kinds", self.schema.module.__name__])
        inputs = [self.compiler, core.compiler_sources(str(file)), declared, one.times, flags]
        if one.rule._received:
            inputs.append("compared decorator settings v1")
        key = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
        stamp = Path(f"{base}.cache")
        if stamp.is_file() and module.is_file() and stamp.read_bytes() == (key + _digest(module)).encode():
            self.reused += 1
            return
        if compile_rule(file, base, module, declared, one.times, flags, key):
            raise SchemaError("compilation failed, see compiler diagnostic")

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


def tried(
    args: list[str],
    modules: list[Path],
    measures: list[Path],
    folder: Folder,
    machine: bool,
    result: dict[str, Any] | None = None,
) -> int:
    """Run the same checks and branch coverage as try FILE. Stream the original output formats."""
    failed = bool(folder.errors)
    if result is not None:
        result.update(rules=[], stopped=folder.stopped())
    elif machine:
        print('{"rules": [')
    for index, module in enumerate(modules):
        invocation = [*args, str(module), *map(str, measures)]
        # The native session keeps slots even after dropping each example map.
        # End its thread before starting the next rule. Keep output in file order.
        with ThreadPoolExecutor(max_workers=1) as worker:
            if machine:
                report = worker.submit(core.try_files, invocation).result()
                entry = json.loads(report)
                if result is None:
                    print("," if index else "", report)
                else:
                    result["rules"].append(entry)
                failed |= bool(entry.get("wrong"))
            else:
                failed |= bool(worker.submit(core.command, "try", invocation).result())
    if machine and result is None:
        print('], "stopped":', json.dumps(folder.stopped()), "}")
    return int(failed)
