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
from uuid import uuid4

from loxodrome import _loxodrome_rs
from loxodrome.rules import core
from loxodrome.rules.errors import NEAREST, SchemaError
from loxodrome.rules.load import Loaded, Use, check_duplicates, rule_ids
from loxodrome.rules.schema import Schema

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


def select(use: Path, files: list[Path], names: list[str], other_ids: dict[Path, str]) -> list[Path]:
    """Keep the order and multiplicity of the request, even when two selectors name the same file."""
    with redirect_stdout(sys.stderr):
        ids = rule_ids(use, files)
    check_duplicates(ids | other_ids)
    by_id = {name: file for file, name in ids.items()}
    by_path = {file.resolve(): file for file in files}
    chosen = []
    for name in names:
        match = by_id.get(name) or by_path.get(Path(name).resolve())
        if match is None:
            raise SchemaError(f"there is no rule {name}. There are: {', '.join(ids.values())}")
        chosen.append(match)
    return chosen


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
                loaded = Use.collect(use, self.errors, set(python))
            self.schema = loaded.schema
            self.rules = {r.file: r for r in loaded.rules}
            self.ids = loaded.ids

    def check_foreign(self, other_ids: dict[Path, str]) -> None:
        """Compare ids across the sources judge chose, including foreign-only collisions."""
        claimed = set(other_ids.values())
        shared = {file: name for file, name in self.ids.items() if name in claimed}
        check_duplicates(shared | other_ids, self.errors)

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
        flags = ["--lines"] if lines else []
        if compile_rule(file, base, module, declared, one.times, flags, key):
            raise SchemaError("compilation failed, see compiler diagnostic")

    def checked(self, schema: Schema, files: list[Path], work: Path, args: list[str]) -> int:
        """Require both the judge's admission checks and the original Python examples."""
        from loxodrome.rules.check import check

        print(f"schema {schema.name} {schema.version}: {len(schema.kinds)} kinds, {len(schema.properties)} properties")
        try:
            stopped = core.check_files(args)
        except ValueError as error:
            raise SchemaError(str(error)) from None
        failed = False
        for file, reason in self.errors.items():
            if file.suffix != ".py":
                print(f"FAILS {file}: {reason}")
                failed = True
        for file in set(files):
            module = str(work / f"{file.stem}.wasm")
            if module in stopped:
                self.errors[file] = stopped.pop(module)
        for file in files:
            name = self.ids.get(file, str(file))
            why = self.errors.get(file)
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
