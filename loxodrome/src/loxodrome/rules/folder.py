"""Build Python rules together. A bad source must not hide any unrelated verdict."""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from stat import S_IMODE
from typing import Any
from uuid import uuid4

from loxodrome.rules import core, inputs
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.schema import Schema

# Bound the type checker's working set and the size of a retry after a bad file.
_BATCH = 64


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
def pending(path: Path) -> Generator[_Output]:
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
    if path.is_file() and path.read_bytes() == text.encode():
        return
    with pending(path) as temporary:
        temporary.path.write_text(text, encoding="utf-8")
        temporary.publish()


def replace(new: Path, module: Path) -> bool:
    """Whether the new module differs. The same one stays as it stands, with its time."""
    if module.is_file() and module.read_bytes() == new.read_bytes():
        return False
    with pending(module) as built:
        shutil.copyfile(new, built.path)
        built.publish()
    return True


class Cache:
    """Keep the modules of Python rules. Count what stays, also when a new build of another language gave the same."""

    def __init__(self, use: Path) -> None:
        self.inputs = inputs.Inputs(use)
        self.reused = 0

    def current(self, base: Path, module: Path, key: str) -> bool:
        """A missing file, damaged stamp or replaced module calls for a fresh build."""
        stamp = Path(f"{base}.cache")
        if not stamp.is_file() or not module.is_file():
            return False
        if stamp.read_bytes() != (key + inputs.digest(module)).encode():
            return False
        self.reused += 1
        return True


def compile_rule(
    one: Loaded, schema: Schema, base: Path, module: Path, flags: list[str], cache: Cache | None = None
) -> int:
    """Compile our own declaration and stamp the bytes we built, even if another build finishes first."""
    declared = one.said(schema)
    flags = [*flags, "--kinds", schema.module.__name__]
    key = None
    if cache:
        key = cache.inputs.python(one, declared, flags)
        if cache.current(base, module, key.text):
            return 0
    said = Path(f"{base}.said.json")
    with pending(said) as declaration, pending(module) as built:
        declaration.path.write_text(declared + "\n", encoding="utf-8")
        args = [*flags, str(one.file), str(declaration.path), str(built.path), str(one.times)]
        status = core.command("compile", args)
        if status:
            return status
        if cache and key and not cache.inputs.settled(key):
            raise SchemaError(f"{one.file}: a source changed during the build. Try again")
        # Hash our own bytes before another writer can replace the destination.
        stamp = key.text + inputs.digest(built.path) if key else None
        declaration.publish()
        built.publish()
        if stamp is not None:
            write_text(Path(f"{base}.cache"), stamp)
    return 0


class Folder:
    """Share the schema and tools. Cache successful compiles only, never verdicts."""

    def __init__(
        self,
        use: Path,
        files: list[Path],
        validate: Callable[[list[Path]], int],
        load: Callable[[Path, dict[Path, str]], Use] = Use.collect,
        *,
        cache: Cache | None = None,
    ) -> None:
        self.errors: dict[Path, str] = {}
        self.cache = cache or Cache(use)
        python = [f for f in files if f.suffix == ".py"]
        for file in python:
            try:
                file.read_bytes()
            except OSError as error:
                self.errors[file] = str(error)
        self.rules: dict[Path, Loaded] = {}
        self.ids: dict[Path, str] = {}
        if python:
            for start in range(0, len(python), _BATCH):
                _check([f for f in python[start : start + _BATCH] if f not in self.errors], validate, self.errors)
            with redirect_stdout(sys.stderr):
                loaded = load(use, self.errors)
            # Only a Python rule asks for it.
            self.schema = loaded.schema  # pyrefly: ignore[possibly-uninitialized-attribute]
            self.rules = {r.file: r for r in loaded.rules}
            self.ids = loaded.ids

    def compile(self, file: Path, base: Path, module: Path, lines: bool) -> None:
        """Keep the actual source closure, settings, schema, budget and compiler in the key."""
        flags = ["--lines"] if lines else []
        if compile_rule(self.rules[file], self.schema, base, module, flags, self.cache):
            raise SchemaError("compilation failed, see compiler diagnostic")

    def stopped(self) -> list[dict[str, str | None]]:
        """Use the report's ordinary stopped list, including the source for failed imports."""
        return [
            {"file": str(path), "rule": self.ids.get(path), "why": why} for path, why in sorted(self.errors.items())
        ]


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
