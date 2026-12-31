"""Content keys for a single invocation. Never carry a tool or source digest into the next build."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterable
from functools import cached_property
from importlib.metadata import version
from pathlib import Path

from loxodrome import _loxodrome_rs
from loxodrome.rules import core
from loxodrome.rules.load import Loaded


def digest(path: Path) -> str:
    """Hash the bytes, even after a same-size save that preserved the timestamp."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _key(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _files(paths: Iterable[Path]) -> str:
    return _key({str(p): digest(p) if p.is_file() else None for p in paths})


class Inputs:
    """Read the common inputs once, and only for the languages being built."""

    def __init__(self, use: Path) -> None:
        self.use = use

    def python(self, one: Loaded, declared: str, flags: list[str]) -> str:
        """Compare the loaded declaration too. Trusted Python can construct examples at import time."""
        return _key(
            self._python,
            self.schema,
            core.compiler_sources(str(one.file)),
            one.settings,
            declared,
            one.times,
            flags,
            bool(one.rule._received),
        )

    @cached_property
    def schema(self) -> str:
        """Include the installed editions of custom measurements."""
        return _files([self.use / "schema.toml", *(self.use / "measures").glob("*.wasm")])

    @cached_property
    def _python(self) -> str:
        library = Path(__file__).parent
        return _key(
            sys.version,
            version("mypy"),
            version("ruff"),
            digest(Path(_loxodrome_rs.__file__)),
            _files([library / "rule.toml", *library.glob("*.py")]),
        )
