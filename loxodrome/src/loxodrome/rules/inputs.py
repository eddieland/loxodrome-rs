"""Content keys of Python rules for a single invocation. Never carry a source digest into the next build."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from importlib.metadata import version
from pathlib import Path

from loxodrome import _loxodrome_rs
from loxodrome.rules import core
from loxodrome.rules.load import Loaded

Stamp = tuple[int, int, int, int]


def stamp(path: Path | str) -> Stamp | None:
    """Every save moves the change time, even one that restores the old text and timestamp."""
    try:
        s = os.stat(path)
    except FileNotFoundError:
        # A dangling settings link still competes with a decorator.
        try:
            s = os.lstat(path)
        except FileNotFoundError:
            return None
    return s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size


def digest(path: Path) -> str:
    """Hash the bytes, even after a same-size save that preserved the timestamp."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


# This process keeps the library that it began with, also after another one is installed.
_LIBRARY = Path(__file__).parent
_LOADED = {p: stamp(p) for p in [_LIBRARY / "rule.toml", *_LIBRARY.glob("*.py")]}
_BEGAN = time.time_ns()


def _compiler() -> Path:
    """Only a build may ask for it. The manual reads the commands with a stand-in, which has no file."""
    return Path(_loxodrome_rs.__file__)


@dataclass(frozen=True)
class Key:
    """What a module is built from, and the files to look at again after the build."""

    text: str
    files: frozenset[Path]


class Inputs:
    """Read each common input once."""

    def __init__(self, use: Path) -> None:
        self.use = use
        self._read: dict[Path, tuple[Stamp | None, object]] = {}

    def settled(self, key: Key) -> bool:
        """Whether no input was saved after it was read."""
        for path in key.files:
            before = _LOADED.get(path, self._read[path][0])
            if stamp(path) != before:
                return False
            # A compiler installed since the import is not the one that this process runs.
            if before and before[2] > _BEGAN and path == _compiler():
                return False
        return True

    def python(self, one: Loaded, declared: str, flags: list[str]) -> Key:
        """Compare the loaded declaration too. Trusted Python can construct examples at import time."""
        names = [name for name, _ in core.compiler_sources(str(one.file))]
        helpers = [Path(*name.split(".")).with_suffix(".py") for name in names[1:]]
        said = [one.settings, declared, one.times, flags, bool(one.rule._received)]
        return self._key([self._checkers, names, said], [*_LOADED, _compiler(), *self._schema, one.file, *helpers])

    def _key(self, parts: list[object], files: Iterable[Path]) -> Key:
        paths = frozenset(files)
        for path in paths - self._read.keys():
            # Look at the time first, so that a save between the two counts as one after the reading.
            self._read[path] = stamp(path), digest(path) if path.is_file() else None
        read = {str(p): self._read[p][1] for p in paths}
        return Key(hashlib.sha256(json.dumps([parts, read], sort_keys=True).encode()).hexdigest(), paths)

    @cached_property
    def _schema(self) -> list[Path]:
        """Include the installed editions of custom measurements."""
        return [self.use / "schema.toml", *(self.use / "measures").glob("*.wasm")]

    @cached_property
    def _checkers(self) -> list[str]:
        return [sys.version, version("mypy"), version("ruff")]
